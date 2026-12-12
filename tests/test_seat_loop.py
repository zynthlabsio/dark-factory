import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import seat_loop


class FakeTransport:
    """Antrean pesan per seat, meniru REST next/processing/processed/post."""

    def __init__(self, queues, outbox):
        self.queues, self.outbox, self.marks = queues, outbox, []
        self.seat = None

    def next_message(self):
        q = self.queues[self.seat]
        return q.pop(0) if q else None

    def mark(self, message_id, status, error=None):
        self.marks.append((self.seat, message_id, status))

    def post(self, mention, content):
        self.outbox.append((self.seat, mention, content))
        self.queues[mention].append(
            {"id": f"m{len(self.outbox)}", "content": content})
        return 201


def run_factory(verdicts):
    queues = {s: [] for s in seat_loop.SEATS}
    queues["planner"].append(
        {"id": "m0", "content": "[JOB abc] [ATTEMPT 1]\nJOB: contoh"})
    outbox, verdicts = [], list(verdicts)

    def fake_llm(system, user):
        if "seat 'checker'" in system:
            return verdicts.pop(0)
        return "hasil seat"

    for _ in range(50):
        progressed = False
        for seat in seat_loop.SEATS:
            t = FakeTransport(queues, outbox)
            t.seat = seat
            if seat_loop.handle_one(seat, t, fake_llm):
                progressed = True
        if not progressed:
            break
    return outbox


def test_pass_first_try():
    out = run_factory(["PASS semua kriteria terbukti"])
    hops = [(a, b) for a, b, _ in out]
    assert hops == [("planner", "builder"), ("builder", "checker"),
                    ("checker", "driver")]  # driver terminal, tidak loop


def test_fail_then_retry_then_pass():
    out = run_factory(["FAIL bukti kurang", "PASS ok"])
    hops = [(a, b) for a, b, _ in out]
    assert ("checker", "builder") in hops  # retry ke builder
    assert "[ATTEMPT 2]" in [c for a, b, c in out if (a, b) == ("checker", "builder")][0]


def test_attempt_cap():
    out = run_factory(["FAIL"] * 10)
    checker_posts = [c for a, b, c in out if a == "checker"]
    assert len(checker_posts) == seat_loop.MAX_ATTEMPTS
    assert "[ATTEMPT 5]" in checker_posts[-1]


def test_route_and_header():
    assert seat_loop.parse_header("[JOB x1] [ATTEMPT 3] isi") == ("x1", 3)
    assert seat_loop.route("checker", "PASS", 1) == ("driver", 1, True)
    assert seat_loop.route("checker", "FAIL", 1) == ("builder", 2, False)
    assert seat_loop.route("planner", "rencana", 1) == ("builder", 1, False)
