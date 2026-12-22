# Perfect: Dark Factory entry

Team **Perfect** · track **exposure** · Starfield Labs × Band Dark Factory Hackathon, December 2026

One work order went into a Band room at 17:37. Five coding agents on four harnesses planned, built, checked and locked all four
stages of the Exposure service, and the final report came **8 hours 12 minutes** later. When the Builder ran out of quota in the
middle of a fix, the Lead handed its work to the Reserve seat, which finished stage 3 and wrote stage 4. No human intervention was
needed to recover the Builder's work.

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
Band Routine every 30 minutes. They carry no instruction, and the Lead received the first 16 only after its final report. The
rest arrived after the work was finished, which is why the room runs to 08:08 although the last stage was locked at 01:49. The
full list and every other disclosure are in [`FACTORY.md`](FACTORY.md#failures-and-disclosures).

## Context and recovery

The models have 1M-token windows (872k for the Builder in Codex). We chose to work in about 400k: Builder and Strategist are
set to 400k and the Lead compacts at about 400k. The Builder was compacted in
the middle of the stage 3 fix, from 359,833 to 95,213 tokens, and went on with the same task. The Verifier was compacted four
times at Antigravity's 256k limit. Work survives this because each seat keeps its state in `notes/state/` and starts every wake-up from that
file and `git log`.
