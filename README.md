# Perfect: Dark Factory entry

Team **Perfect** · track **exposure** · Starfield Labs × Band Dark Factory Hackathon, December 2026

One work order went into a Band room at 17:37. Five coding agents on four harnesses planned, built, checked and locked all four
stages of the Exposure service, and the final report came **8 hours 12 minutes** later. Counted as the event guide counts it, from
the first to the last seat message, the room runs 14 h 31 min: the Lead went on answering an automatic check-in after the work
was finished.

**A seat ran out of quota and the run went on.** At 21:16:06, in the middle of a stage 3 fix, the Builder hit its Codex limit
(`113cdc3f` in `room.json`). At 21:19:57 the Lead handed the full task, the branch and the uncommitted changes to the Reserve seat,
on another provider (`d7f9fcab`). Reserve finished stage 3 and wrote stage 4. No human intervention was needed to recover the
Builder's work.

**The app.** The Exposure service tracks which of up to 300 deployments run a package version named in a security advisory, and
plans upgrades inside each deployment's maintenance windows and a daily slot limit, so the quarter's risk-weighted exposure
(criticality × severity, ×10 once exploited, ×5 past fix-by) stays as low as possible. It also serves an operations dashboard at
`/dashboard`.

<p>
<img src="docs/dashboard-desktop.png" alt="Stage 4 dashboard, desktop" width="70%">
<img src="docs/dashboard-phone.png" alt="Stage 4 dashboard, phone width 390 px" width="22%">
</p>

Screenshots taken by the team after the run from the unchanged `stage-4-locked` build, with a generated quarter loaded.

## Run the app

```sh
docker build -t exposure-stage-4 stage-4
docker run --rm -e PORT=8080 -p 8080:8080 exposure-stage-4
```

Then open `http://localhost:8080/dashboard`. Details are in `stage-4/RUN.md`.

### Map of `stage-4/server.py`

| Lines | What is there |
|---|---|
| 1-128 | SQLite storage, in-memory indexes |
| 129-384 | errors, field checks, version ordering per ecosystem, range matching, exposure updates, reset |
| 385-591 | request validation by route, then the writes |
| 592-985 | the planner, `make_plan` |
| 986-1168 | export checksum, history reads (`as_of`, `known`), summary |
| 1169-1210 | import of exports from earlier stages |
| 1211-1387 | HTTP handler and server |

## How to read this repository

| Path | What it is |
|---|---|
| `FACTORY.md` | the factory: seats, design choices, what it caught, what went wrong, costs, how to reproduce it. Start here |
| `mandates/` | one standing-instruction file per seat, each naming its harness, model and effort |
| `room.json` | the full Band room of the submitted run, downloaded unchanged |
| `usage.json` | token usage from `harness usage` (the Codex and Claude Code seats; the rest are in `FACTORY.md`) |
| `stage-1/` … `stage-4/` | one complete, buildable service per stage, each with its `Dockerfile` and `RUN.md` |
| `notes/` | the seats' working record: requirement registry, checks, measurements, decisions, state and usage |
| `setup/` | launchers, seat configs, the check-in routine and the watchdog used around the run |

Tags `stage-1-locked` … `stage-4-locked` mark the revision that received each stage's FINAL PASS. The final revision is
`8fb35860e45c158fbe4eb5b2bacc465d548ceca6`. The seats' branches are kept as they left them, including the two rejected
Strategist candidates.

All product code and notes were written by the seats in the room. `README.md`, `FACTORY.md`, `docs/` and `setup/` come from the
team, and the mandate files were renamed after the run to match the seat names.

## Please read: messages that look human but are not

`room.json` holds 30 entries under the owner's name. One is the work order. The other 29 say "Check in." and were posted by a
Band Routine every 30 minutes. They carry no instruction. Sixteen were posted before the final report: Band marked the first as
delivered to the Lead at 18:08, during the run, and the other 15 after the report. All 16 are marked processed only after it, and
no seat answered or acted on one before it. The Verifier could see some of them when it listed the room. Slide 13 in our video says
none reached the Lead before its final report; this paragraph is the exact version. The other 13 arrived after the work was
finished, which is why the room runs to 08:08 although the last stage was locked at 01:49. The full list and every other disclosure are in [`FACTORY.md`](FACTORY.md#failures-and-disclosures).

## Known limits of the code

We found these after the run, so the submitted code still has them: slow plans on stages 1 and 2 under stress, history lost when
stage 4 imports a stage 3 export, a connection closed without notice after an error, and two gaps in import checks. Details and measurements are in
[`FACTORY.md`](FACTORY.md#defects-found-after-the-run).

## Context and recovery

The models have 1M-token windows (872k for the Builder in Codex). We chose to work in about 400k: Builder and Strategist are
set to 400k and the Lead compacts at about 400k. The Builder was compacted in
the middle of the stage 3 fix, from 359,833 to 95,213 tokens, and went on with the same task. The Verifier was compacted four
times at Antigravity's 256k limit. Work survives this because each seat keeps its state in `notes/state/` and starts every wake-up from that
file and `git log`.
