# Dark Factory — 4-seat BAND factory by Zynth Labs

Driver / planner / builder / checker seats with fully generic
mandates, running headless as REST polling loops on BAND.
See [FACTORY.md](FACTORY.md) for the design and the locked runtime
pattern.

## Quick start

    cp .env.example .env   # fill in BAND seat ids/keys + model endpoint
    python3 -m venv .venv && .venv/bin/pip install requests pytest
    .venv/bin/python -m pytest tests/ -q        # offline suite
    .venv/bin/python seat_loop.py run driver    # one process per seat
    .venv/bin/python seat_loop.py run planner
    .venv/bin/python seat_loop.py run builder
    .venv/bin/python seat_loop.py run checker
    .venv/bin/python seat_loop.py kickoff "<job text>"

Credentials come from environment variables only — never commit
`.env` or `agent_config.yaml` (both gitignored).

## Layout

- `seat_loop.py` — REST seat loop (poll → claim → reply → processed)
- `mandates/` — generic mandate per seat
- `factory.py` — env checks, offline handoff simulation, SDK config
- `tests/` — offline tests (routing, retry, attempt cap, permissions)
- `record_room.sh` — Xvfb + ffmpeg room recording for BAND Desktop
