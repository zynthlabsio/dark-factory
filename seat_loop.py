"""Dark Factory seat loop — pola REST polling (terkunci 12 Des 2026).

Kenapa REST, bukan LangGraphAdapter SDK: adapter terbukti connect +
join room + terima mention, tapi turn berakhir "without a reply" di 4
model kecil berbeda. Pola yang terbukti live adalah Agent REST API:
  GET  /api/v1/agent/chats/{room}/messages/next   (204 = tidak ada kerja)
  POST /api/v1/agent/chats/{room}/messages/{id}/processing
  POST /api/v1/agent/chats/{room}/messages        (balas + mention seat berikut)
  POST /api/v1/agent/chats/{room}/messages/{id}/processed | /failed

Alur seat: driver -> planner -> builder -> checker.
Checker PASS -> driver (selesai). Checker FAIL -> builder (retry,
maks MAX_ATTEMPTS, sesudah itu driver menyatakan terblokir).
Keadaan job dibawa di header pesan: [JOB <id>] [ATTEMPT <n>].

Kredensial hanya dari env (lihat .env.example). Model: endpoint
OpenAI-compatible dari MODEL_BASE_URL / MODEL_API_KEY / MODEL_NAME.
Mandate tiap seat generik (mandates/*.md); detail job hanya di pesan.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
SEATS = ("driver", "planner", "builder", "checker")
NEXT_SEAT = {"driver": "planner", "planner": "builder",
             "builder": "checker", "checker": "driver"}
MAX_ATTEMPTS = 5
API = os.environ.get("BAND_API_BASE", "https://app.band.ai")
ROOM = os.environ.get("BAND_ROOM_ID", "30cd425c-75d6-4a07-bf1a-03c713b1980a")
HEADER = re.compile(r"\[JOB ([A-Za-z0-9-]+)\] \[ATTEMPT (\d+)\]")


def load_dotenv() -> None:
    env_file = HERE / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def mandate(seat: str) -> str:
    return (HERE / "mandates" / f"{seat}.md").read_text(encoding="utf-8").strip()


class BandRest:
    """Transport REST per seat. session bisa diganti fake untuk uji offline."""

    def __init__(self, seat: str, session=None):
        self.seat = seat
        self.session = session or requests.Session()
        self.key = os.environ[f"BAND_{seat.upper()}_API_KEY"]

    def _call(self, method: str, path: str, payload: dict | None = None):
        return self.session.request(
            method, f"{API}/api/v1/agent/chats/{ROOM}{path}",
            headers={"X-API-Key": self.key}, json=payload, timeout=30)

    def next_message(self) -> dict | None:
        r = self._call("GET", "/messages/next")
        if r.status_code == 204:
            return None
        r.raise_for_status()
        data = r.json()
        return data.get("data") or data

    def mark(self, message_id: str, status: str, error: str | None = None) -> None:
        payload = {"error": error} if error else None
        self._call("POST", f"/messages/{message_id}/{status}", payload)

    def post(self, mention: str, content: str) -> int:
        r = self._call("POST", "/messages", {"message": {
            "content": f"@{mention} {content}",
            "mentions": [{"id": os.environ[f"BAND_{mention.upper()}_AGENT_ID"],
                          "name": mention}]}})
        return r.status_code


def llm(system: str, user: str) -> str:
    r = requests.post(
        os.environ["MODEL_BASE_URL"].rstrip("/") + "/chat/completions",
        headers={"Authorization": f"Bearer {os.environ['MODEL_API_KEY']}"},
        json={"model": os.environ["MODEL_NAME"],
              "messages": [{"role": "system", "content": system},
                           {"role": "user", "content": user}],
              "max_tokens": 2000, "temperature": 0},
        timeout=180)
    r.raise_for_status()
    return (r.json()["choices"][0]["message"].get("content") or "").strip()


def parse_header(content: str) -> tuple[str, int]:
    m = HEADER.search(content or "")
    return (m.group(1), int(m.group(2))) if m else ("unknown", 1)


def route(seat: str, reply: str, attempt: int) -> tuple[str, int, bool]:
    """Tentukan seat berikutnya. Return (next_seat, attempt_baru, selesai)."""
    if seat == "checker":
        if reply.upper().lstrip().startswith("PASS"):
            return "driver", attempt, True
        if attempt >= MAX_ATTEMPTS:
            return "driver", attempt, True  # terblokir, driver yang menyatakan
        return "builder", attempt + 1, False
    return NEXT_SEAT[seat], attempt, False


def handle_one(seat: str, transport: BandRest, llm_fn=llm) -> bool:
    """Proses satu pesan untuk seat ini. False bila tidak ada kerja."""
    msg = transport.next_message()
    if not msg:
        return False
    msg_id = str(msg.get("id") or "")
    content = str(msg.get("content") or "")
    job_id, attempt = parse_header(content)
    if msg_id:
        transport.mark(msg_id, "processing")
    # Driver terminal: verdict checker yang masuk ke driver mengakhiri job,
    # tidak diteruskan lagi (menghindari loop driver->planner tanpa akhir).
    if seat == "driver" and re.search(r"\b(PASS|FAIL)\b", content):
        verdict = "LOLOS" if "PASS" in content else "TERBLOKIR"
        print(f"driver: job {job_id} {verdict} (attempt {attempt})", flush=True)
        if msg_id:
            transport.mark(msg_id, "processed")
        return True
    try:
        system = (f"Kamu seat '{seat}' di factory 4 seat. Mandate-mu:\n"
                  f"{mandate(seat)}\nJawab singkat dan konkret. "
                  + ("Awali jawaban dengan PASS bila semua kriteria terbukti, "
                     "FAIL bila tidak, lalu alasan spesifik."
                     if seat == "checker" else ""))
        reply = llm_fn(system, content)
        nxt, attempt, done = route(seat, reply, attempt)
        if seat == "driver" and done:
            reply = f"SELESAI. {reply}"
        status = transport.post(
            nxt, f"[JOB {job_id}] [ATTEMPT {attempt}]\n{reply}")
        if status >= 300:
            raise RuntimeError(f"post ke {nxt} HTTP {status}")
        if msg_id:
            transport.mark(msg_id, "processed")
        print(f"{seat} -> {nxt} (job {job_id}, attempt {attempt})", flush=True)
        return True
    except Exception as exc:  # tandai failed supaya bisa di-retry platform
        if msg_id:
            transport.mark(msg_id, "failed", str(exc)[:300])
        raise


def run_seat(seat: str, poll_seconds: float = 5.0, once: bool = False) -> int:
    load_dotenv()
    transport = BandRest(seat)
    while True:
        try:
            worked = handle_one(seat, transport)
        except Exception as exc:
            print(f"{seat}: error {exc}", file=sys.stderr, flush=True)
            worked = False
        if once:
            return 0
        if not worked:
            time.sleep(poll_seconds)


def kickoff(job: str) -> int:
    """Driver memposting job baru ke planner."""
    load_dotenv()
    job_id = uuid.uuid4().hex[:8]
    status = BandRest("driver").post(
        "planner", f"[JOB {job_id}] [ATTEMPT 1]\nJOB: {job}\n"
                   "Buat rencana + kriteria penerimaan, kirim ke builder.")
    print(f"kickoff job {job_id}: HTTP {status}")
    return 0 if status < 300 else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("kickoff", help="driver memposting job ke planner")
    k.add_argument("job")
    r = sub.add_parser("run", help="loop polling satu seat")
    r.add_argument("seat", choices=SEATS)
    r.add_argument("--once", action="store_true", help="satu siklus lalu keluar")
    r.add_argument("--poll", type=float, default=5.0)
    args = p.parse_args(argv)
    if args.cmd == "kickoff":
        return kickoff(args.job)
    return run_seat(args.seat, args.poll, args.once)


if __name__ == "__main__":
    sys.exit(main())
