"""Dark Factory 4-seat factory: driver / planner / builder / checker.

Kredensial HANYA dari environment variable (lihat .env.example).
SDK `band` diimpor lazy di run_seat() supaya dry-run/test offline jalan
tanpa SDK terpasang. Pola SDK mengikuti docs.band.ai/quickstart
(band-sdk 9.3.x): Agent.from_config(key, adapter=LangGraphAdapter(llm=...)),
agent_config.yaml berisi agent_id+api_key per seat — file itu digenerate
dari env ke .runtime/ (mode 600, gitignored), tidak pernah dikomit.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import stat
import sys
from pathlib import Path

SEATS = ("driver", "planner", "builder", "checker")
HERE = Path(__file__).resolve().parent


def seat_env_names(seat: str) -> tuple[str, str]:
    return (f"BAND_{seat.upper()}_AGENT_ID", f"BAND_{seat.upper()}_API_KEY")


def missing_env() -> list[str]:
    names: list[str] = []
    for seat in SEATS:
        names.extend(seat_env_names(seat))
    names += ["MODEL_BASE_URL", "MODEL_API_KEY", "MODEL_NAME"]
    return [n for n in names if not os.environ.get(n)]


def mandate(seat: str) -> str:
    return (HERE / "mandates" / f"{seat}.md").read_text(encoding="utf-8").strip()


def write_agent_config(runtime_dir: Path | None = None) -> Path:
    """Generate agent_config.yaml dari env. Nilai tidak dicetak ke mana pun."""
    missing = missing_env()
    if missing:
        raise SystemExit(f"env belum lengkap (nama saja): {', '.join(missing)}")
    runtime_dir = runtime_dir or (HERE / ".runtime")
    runtime_dir.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for seat in SEATS:
        id_name, key_name = seat_env_names(seat)
        lines += [f"{seat}:", f'  agent_id: "{os.environ[id_name]}"',
                  f'  api_key: "{os.environ[key_name]}"']
    path = runtime_dir / "agent_config.yaml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return path


# --- Mesin handoff offline (dry-run): driver->planner->builder->checker ---
def simulate(job: str, checker_verdicts: list[bool] | None = None) -> list[str]:
    """Simulasi alur handoff tanpa jaringan/model, untuk uji kerangka."""
    verdicts = list(checker_verdicts or [True])
    log = [f"driver: job diterima: {job}", "driver -> planner: pecah jadi langkah + kriteria"]
    log.append("planner -> builder: rencana + kriteria penerimaan")
    attempt = 0
    while True:
        attempt += 1
        log.append(f"builder -> checker: hasil percobaan {attempt} + bukti uji")
        ok = verdicts.pop(0) if verdicts else True
        if ok:
            log.append("checker: LOLOS (semua kriteria terbukti)")
            log.append("driver: selesai")
            return log
        log.append("checker: TOLAK (bukti kurang) -> builder perbaiki")
        if attempt >= 5:
            log.append("driver: terblokir setelah 5 percobaan")
            return log


async def run_seat(seat: str) -> None:
    """Jalankan satu seat melawan BAND. Butuh band-sdk terpasang + env lengkap."""
    config_path = write_agent_config()
    os.chdir(config_path.parent)  # SDK membaca agent_config.yaml dari cwd
    from band import Agent, configure_logging  # lazy: SDK pihak ketiga
    from band.adapters import LangGraphAdapter
    from langchain_openai import ChatOpenAI
    from langgraph.checkpoint.memory import InMemorySaver

    configure_logging()
    llm = ChatOpenAI(
        model=os.environ["MODEL_NAME"],
        base_url=os.environ["MODEL_BASE_URL"],
        api_key=os.environ["MODEL_API_KEY"],
    )
    adapter = LangGraphAdapter(llm=llm, checkpointer=InMemorySaver())
    agent = Agent.from_config(seat, adapter=adapter)
    await agent.run()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check-env", help="cek nama env yang belum terisi (tanpa nilai)")
    d = sub.add_parser("dry-run", help="simulasi handoff offline")
    d.add_argument("job", nargs="?", default="contoh job")
    r = sub.add_parser("run", help="jalankan seat (butuh SDK + env)")
    r.add_argument("seat", choices=SEATS)
    args = p.parse_args(argv)

    if args.cmd == "check-env":
        missing = missing_env()
        if missing:
            print("belum terisi:", ", ".join(missing))
            return 1
        print("env lengkap untuk 4 seat + model")
        return 0
    if args.cmd == "dry-run":
        for seat in SEATS:
            assert mandate(seat), seat
        print("\n".join(simulate(args.job, [False, True])))
        return 0
    asyncio.run(run_seat(args.seat))
    return 0


if __name__ == "__main__":
    sys.exit(main())
