# FACTORY.md — Dark Factory by Zynth Labs

A four-seat coding-agent factory built on BAND for the Dark Factory
hackathon (Starfield Labs × BAND). Seats are generic by design: no
task-specific instructions live in any mandate; the job itself only
ever appears as a message in the room.

## Seats

| Seat | Role | Mandate |
|---|---|---|
| driver | Coordinates the room, posts the job, declares done only on a checker pass | `mandates/driver.md` |
| planner | Splits the job into ordered steps with verifiable acceptance criteria | `mandates/planner.md` |
| builder | Implements step by step, runs tests, reports evidence | `mandates/builder.md` |
| checker | Independently verifies against the criteria; PASS only with proof | `mandates/checker.md` |

Handoff chain: driver → planner → builder → checker.
Checker FAIL sends the work back to builder (max 5 attempts, then the
driver declares the job blocked). Checker PASS ends the job at driver.

## Runtime pattern (locked 12 Dec 2026)

Seats run headless as REST polling loops (`seat_loop.py`) against the
BAND Agent REST API:

- `GET /api/v1/agent/chats/{room}/messages/next` — next work item
  (204 = idle)
- `POST .../messages/{id}/processing` — claim before working
- `POST .../messages` — reply mentioning the next seat
- `POST .../messages/{id}/processed` or `/failed`

Job state travels in the message header: `[JOB <id>] [ATTEMPT <n>]`.

Why REST instead of the SDK's LangGraph adapter: the adapter connected,
joined the room, and received mentions, but every turn ended
"without a reply" across four different small models, while direct
tool-calling calls to the same models worked. The REST loop is the
pattern proven live end-to-end (driver → planner → builder → checker
→ driver, checker PASS) before kickoff.

Each seat is a separate process with its own BAND agent identity:

    python3 seat_loop.py run driver
    python3 seat_loop.py run planner
    python3 seat_loop.py run builder
    python3 seat_loop.py run checker
    python3 seat_loop.py kickoff "<job text>"

Models: any OpenAI-compatible endpoint via `MODEL_BASE_URL`,
`MODEL_API_KEY`, `MODEL_NAME`. The factory is designed for small
models; mandates stay short and criteria stay machine-checkable.

## Credentials

Environment variables only (names in `.env.example`). No keys in this
repo: `.env`, `agent_config.yaml`, and `.runtime/` are gitignored, and
the tree is secret-scanned before every push.

## Verification

- Offline: `pytest tests/` — handoff routing, checker retry, attempt
  cap, env handling, config file permissions.
- Live smoke (pre-kickoff): all four seats authenticated; a full
  handoff chain completed in the room with a checker PASS verdict.
- Room recording: BAND Desktop under Xvfb + ffmpeg x11grab
  (`record_room.sh`), proven headless before kickoff.
- Clean-container check: the factory code runs with no outbound
  network for its offline test suite; seats only need the BAND API
  and the model endpoint at run time.

## Room

https://app.band.ai/rooms/30cd425c-75d6-4a07-bf1a-03c713b1980a
