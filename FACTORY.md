# FACTORY.md

Team Perfect · track `exposure` · submitted run: Band room `Dark Factory R7`

## Run at a glance

| | |
|---|---|
| Stages completed | 4 of 4, each locked with a `stage-N-locked` tag |
| Final revision built by the seats | `stage-4-locked` = `8fb35860e45c158fbe4eb5b2bacc465d548ceca6` |
| Official harness on that revision | stages 1-4 pass on a clean clone (8/8, 12/12, 6/6, 6/6). These are the shipped checks, a portion of the judging tests |
| Human input | one dispatch, 21.12 17:37:20 Kyiv (`66a29288`). No person wrote anything else in the room |
| Automatic input | 29 "Check in." messages from a Band Routine. The Lead processed none of them before its final report, see Disclosures |
| Seats | 5, on four harnesses and four model providers' subscriptions |
| Dispatch to the Lead's final report | **8 h 12 min** (17:37:20 to 01:49:26) |
| First to last seat message in the room | 14 h 31 min. The difference is the Lead answering the routine after the work was finished, see Disclosures |

After `stage-4-locked` the seats committed nothing. The commits on top are the team's packaging: `README.md`,
`FACTORY.md`, `room.json`, `usage.json`, `docs/`, `setup/`, and a rename of the five mandate files so that each carries its
seat's full name (`lead.md` became `r7-lead.md`; the text is unchanged). Nothing under `stage-N/` was touched.

## Seats

| Seat | Harness | Model | Subscription | Effort | Owns |
|---|---|---|---|---|---|
| Lead | OpenCode 2.6.6 | deepseek-v4.1-flash | OpenCode Go | high | stages, work items, routing, merges into `main`, lock tags. Writes no product code and no tests |
| Builder | Codex CLI 0.179.0 | gpt-6.1-terra | OpenAI | high | product code |
| Verifier | Antigravity 1.6.1 | gemini-helium (72 of 737 calls ran on gemini-4-neon, see Disclosures) | Google | high | requirement registry, checks, measurements, every verdict |
| Strategist | Claude Code 2.1.354 | claude-sonnet-5-5 | Anthropic | high | a better plan than the baseline, on a revision that already passed |
| Reserve | OpenCode 2.6.6 | muse-ember-1.1 | OpenCode Go | high | the unfinished item of a seat that is silent or out of quota |

Full standing instructions are in `mandates/`. Each seat ran from its own config home with empty memory, skills disabled and
global instruction files disabled. The launchers and configs are in `setup/`.

Why five seats on different subscriptions: one exhausted quota or one provider outage must not stop the run. In this run a
quota did run out, and the run went on.

## The moment that tested the design: a seat ran out of quota

| Kyiv time | Event | Message |
|---|---|---|
| 21:10:54 | Verifier: fourth BLOCKED on stage 3 | `16183c6f` |
| 21:16:06 | Builder: "You've hit your usage limit", mid-turn, with uncommitted changes | `113cdc3f` |
| 21:19:55 | Lead tells Builder to stand down | `6763125f` |
| 21:19:57 | Lead transfers the item to Reserve: full job text, branch, uncommitted changes | `d7f9fcab` |
| 21:54:31 | Reserve reports `4e56dde` | `39406359` |
| 22:07:54 | Verifier: BLOCKED, 525.1 / 631.7 ms | `ada8bad0` |
| 22:29:50 | Reserve reports `40c7f43` | `e4985876` |
| 22:46:03 | Verifier: baseline PASS, 254.3 / 237.1 ms | `1301b9ab` |

At 23:44:06 the Lead gave Reserve the whole of stage 4 without trying the Builder first: "You are assigned this item
directly because the builder is out of quota." Reserve committed a full implementation about ten minutes later.

In R5 the Reserve seat came up read-only and answered NOT RUN. In R7 it finished the item.

## How a stage runs

```mermaid
flowchart TD
    D[Single human dispatch] --> L[Lead reads the whole stage spec]
    L --> V[Verifier: numbered requirement registry and checks, before any code]
    V -->|prep done| B[Builder implements]
    B --> C[Verifier: clean copy, network off, official checker, own checks]
    C -->|BLOCKED, quoting the spec line| B
    C -->|baseline PASS, stages 1-2| F[Final verdict]
    C -->|baseline PASS, stages 3-4| S[Strategist: at most two candidates]
    S --> M[Verifier measures each candidate on the same cases]
    M --> I[Lead integrates the kept candidate]
    I --> F
    F -->|PASS, stages 3-4 after one held-out run| G[Lead fast-forwards main, tags stage-N-locked]
    G --> N[Next spec is opened only now]
    L -.->|seat silent or out of quota| R[Reserve takes the item over]
```

- **The author never accepts its own work.** The Verifier writes the checks and gives every verdict. It does not edit the product.
- **A BLOCKED quotes the requirement it breaks.** An edge case the text does not state is a note, never a block.
- **Latency headroom is a gate.** Anything over half the stated limit is BLOCKED, measured over a full generated period.
- **A candidate has to earn its place.** It must beat the baseline by more than two standard errors and still win with its
  best case left out. The Strategist never sees the generator or the scorer, only the Verifier's numbers.
- **Files and git over memory.** Every wake-up starts with `notes/state/<seat>.md` and `git log`.

## Timeline (Kyiv time, UTC+2)

| Event | Time | Stage took |
|---|---|---|
| Dispatch | 17:37:20 | |
| Stage 1 locked | 18:04:57 | 28 min |
| Stage 2 locked | 18:45:52 | 41 min |
| Stage 3 baseline PASS | 22:46:03 | |
| Stage 3 locked | 23:37:34 | 4 h 52 min |
| Stage 4 baseline PASS | 00:28:47 | |
| Stage 4 FINAL PASS | 01:46:03 | |
| Stage 4 locked | 01:49:10 | 2 h 12 min |
| Lead's final report (`ca756b18`) | 01:49:26 | |

The Lead worked through all of it in one continuous turn, from 17:37:21 to 01:49:26.

## Who did the work

| Seat | Commits | Room messages | Tool calls |
|---|---:|---:|---:|
| Lead | 11 | 44 | 372 |
| Builder | 9 | 10 | 427 |
| Verifier | 21 | 33 | 904 |
| Strategist | 12 | 8 | 69 |
| Reserve | 4 | 9 | 310 |

Counted up to the end of the Lead's first turn, which includes the final report and its repeat five seconds later. The Lead commits
under its own Git name. The other four seats share one, `Dark Factory`, so their commits are attributed by branch, subject and the
seat's report in the room. The first commit (`1c1b022`) uses the shared name too, but the team made it before the dispatch. It
holds the mandates, `README.md` and `.gitignore`.

Every commit that changed a stage folder, with the room message in which its author first reported it:

| Seat | Commit (message) |
|---|---|
| Builder | `d0c9d6e` (`34b636e5`), `f661707` (`f08881bc`), `f67485f` (`5d841d2b`), `5811cea` (`00585fdb`), `f6c2d4b` (`e1e96ef2`), `42f9578` (`20910e07`), `1fef1a6` (`cbbc52a2`), `cc011f2` (`65058caf`), `68c8c8c` (`8e7e446f`) |
| Reserve | `4e56dde` (`39406359`), `40c7f43` (`e4985876`), `6189d30` (`74d69f26`), `df37dff` (`2c4f3145`) |
| Strategist | `d328f26` and `d24c52c` (`a69ce132`), `5a25062` and `ab4d620` (`5f253a9a`) |

## Reviews that changed the code

| Stage | Verdict on | Slowest `POST /plans`, run 1 / run 2 | Outcome |
|---|---|---|---|
| 2 | `f661707` | 529.5 / 569.0 ms | BLOCKED, fixed by Builder `f67485f` (144.7 / 181.2 ms) |
| 3 | `f6c2d4b` | client timeout over 10 s | BLOCKED |
| 3 | `1fef1a6` | 619.9 / 482.6 ms | BLOCKED |
| 3 | `cc011f2` | 664.8 / 602.8 ms | BLOCKED |
| 3 | `68c8c8c` | 601.4 / 449.8 ms | BLOCKED |
| 3 | `4e56dde` | 525.1 / 631.7 ms | BLOCKED |
| 3 | `40c7f43` | 254.3 / 237.1 ms | baseline PASS |

Stage 4, one more block, and not about speed. Reserve committed the whole stage at 23:53:47 (`6189d30`), about ten minutes
after the handoff. The official checker passed all four stages on it (8/8, 12/12, 6/6, 6/6). The Verifier still blocked it at
00:19:49 (`033267e`): after importing a stage 3 export, an exposure closed and reopened on the import's last day kept its old
`opened_day` (5 instead of 20). The shipped checks do not cover that case. Reserve fixed it in `df37dff`
(00:22:56) and the Verifier passed the baseline at 00:28:47 (`b8bf720`).

The gate is ours: half of the 1 s limit in the spec (reset and import have 10 s). Among the checks in this
table, only the first stage 3 revision broke the 1 s limit itself. Stress tests after the run found more cases, see
[Defects found after the run](#defects-found-after-the-run).

One full loop in `room.json`: Verifier BLOCKED `1ce32021` (00:20:08), Lead hands over the fix `8e9e383b` (00:20:29), Reserve
reports it `2c4f3145` (00:23:11), Lead asks for a recheck `b80bcc20` (00:27:01), Verifier PASS `bf702883` (00:29:01).

## Strategist record

Stage 3, baseline validation loss 8,806,272,792 over four profiles.

| Candidate | Idea | Result |
|---|---|---|
| `d328f26` | rank by the cost of deferring to the next plannable day | loss -1.75% (-154,030,022, SE 44,350,457, better on 4 of 4), slowest plan 354.2 ms. Kept by the Lead, stage 3 FINAL PASS `dd4999a` |
| `d24c52c` | rank by value per slot | loss -16.11% (-1,418,910,195, SE 405,284,626, better on 4 of 4), slowest plan 586.0 ms, 2 calls over our 500 ms gate, none over the 1 s limit. Rejected: fails the gate, and the two-candidate budget was spent |

Stage 4, baseline validation loss 9,392,131,379 over five profiles (`df37dff`). Measured by the Verifier in `e44631d`.

| Candidate | Idea | Result |
|---|---|---|
| `5a25062` | rank a unit by every exposure its upgrade closes | loss -21.87% (-2,054,177,853, SE 836,883,340, better on 5 of 5), slowest plan 267.7 ms. Kept by the Lead at 01:29:04 (`491e560`) |
| `ab4d620` | the same plus sums for groups that share a slot | loss -26.45% (SE 810,598,073, better on 5 of 5), one plan at 502.2 ms on `dense_deps`, over our 500 ms gate. Rejected by the Lead |

Between the two the difference is not significant (0.78 standard errors; the second wins on 2 of 5 profiles).

Stage 4 FINAL verdict (`8fb3586`, single held-out run after the freeze, five profiles): loss 7,762,180,901, slowest response
319.8 ms, none over 500 ms. The official checker passes 8/8, 12/12, 6/6 and 6/6. We reran the shipped checks on a fresh clone
of `stage-4-locked` after the run: all four stages pass.

## Exposure score, our own estimate

After the run the team played 20 fresh quarters with the official simulator against the four stage folders: 3 each on
stages 1 and 2, 6 on stage 3, 8 on stage 4. The starting policy is our own build from the specs, played on the same quarters.
Scores use the event's `held.quarter_score`: 0 is the starting policy, 100 is no loss at all. The judges play other quarters
and scale each stage to a full mark we do not know.

| Stage (weight) | R7, submitted | R5, our earlier run | R7 loss against the starting policy | Slowest R7 request |
|---|---:|---:|---:|---:|
| 1 (1 of 10) | 0.0 | 33.6 | 0.0% | 140 ms |
| 2 (2 of 10) | 0.0 | 46.7 | 0.0% | 152 ms |
| 3 (3 of 10) | 48.4 | 18.0 | -47.7%, better on 6 of 6 | 314 ms |
| 4 (4 of 10) | 39.8 | 14.8 | -40.9%, better on 8 of 8 | 323 ms |
| **Weighted** | **30.4** | **24.0** | | |

No quarter broke a rule, in either run.

**What this shows against us.** On stages 1 and 2 our plans match the starting policy exactly, so those stages earn nothing
here. We had taken the Strategist off them to save time, and nobody else was asked to beat the policy. R5 did beat it there.
The time went into stages 3 and 4, which weigh 70%.

## Context windows, compaction and picking the work back up

The models allow far more than we use: every seat's model has a 1M-token window, except the Builder's, which Codex caps at 872k.
We chose to work in about 400k. The Verifier's 256k is Antigravity's limit, not the model's.

| Seat | Model window | Working window | How it compacts |
|---|---:|---|---|
| Builder (Codex) | 872k | 400k configured, 380k effective in Codex telemetry | automatic |
| Strategist (Claude Code) | 1M | 400k (`CLAUDE_CODE_AUTO_COMPACT_WINDOW=400000`) | automatic |
| Lead, Reserve (OpenCode) | 1M | compaction buffer 60%, so compaction starts at about 400k | automatic |
| Verifier (Antigravity) | 1M | 256,000, Antigravity's own limit; we did not set it | automatic |

**A compaction under pressure.** At 21:12:28, in the middle of the stage 3 latency fix, the Builder's context was
compacted from 359,833 to 95,213 tokens. It kept working on the same item: its functional, upgrade, concurrency,
durability and volume checks finished about three minutes later (slowest plan 429 ms in its own run). At 21:16:06 it
ran out of quota. Reserve then continued from the branch and the uncommitted files, with none of the Builder's context.

Why this works: the state of the work is never only in a context window. Each seat keeps `notes/state/<seat>.md`, every
wake-up starts with that file and `git log`, and the Lead pastes the full requirement text into every handoff.

The Lead ended the run at 355,790 tokens, under its 400k compaction point.

**The Verifier compacted four times**, each time at about Antigravity's own limit of 256,000 tokens. The counts below are the
input of the last model call before and the first call after, from Antigravity's conversation database.

In `room.json` the Verifier's "context" readings are about twice as high, 484k to 583k just before these compactions. They
appear to count cached tokens twice. Antigravity's own counter in the same database stood at 255,974, 255,473, 255,691 and
243,112 at the four calls below, next to a stored value of 256,000.

| Kyiv time | Tokens before | Tokens after | Around it |
|---|---:|---:|---|
| 18:04:52 | 240,293 | 31,859 | then confirmed the stage 1 lock and prepared stage 2 |
| 18:32:25 | 287,462 | 38,690 | stage 2 BLOCKED verdict posted at 18:33:39 |
| 19:23:33 | 270,827 | 26,136 | right after committing the first stage 3 BLOCKED verdict |
| 23:39:04 | 252,860 | 26,968 | then finished the stage 4 prep, committed at 23:43:29 (`84b49d9`) |

## Failures and disclosures

- **Automatic check-ins.** A Band Routine posted "Check in." to the Lead every 30 minutes, 29 times, from 21.12 18:08 to 22.12
  08:08. Band signs routine messages with the account owner's name, so in `room.json` they look like messages from a person.
  They carry no instruction. Sixteen were posted before the final report. `room.json` marks the first (`694f6dcc`) as delivered to
  the Lead at 18:08:09, during the run, and the other 15 as delivered after the report. All 16 are marked processed only after
  it, because the Lead was inside one continuous turn. The Verifier saw some of them in its room listings. No seat answered or
  acted on one before the final report. The Lead's first answer to a check-in is at 01:50:16. The routine was meant as a
  heartbeat in case the Lead stopped. Definition: `setup/check-in-routine.json`. Times (Kyiv): 18:08, 18:38, 19:08, 19:38, 20:08, 20:38, 21:08, 21:38, 22:08, 22:38, 23:08, 23:38, 00:08, 00:38, 01:08, 01:38, 02:08, 02:38, 03:08, 03:38, 04:08, 04:38, 05:08, 05:38, 06:08, 06:38, 07:08, 07:38, 08:08.
- **The room stayed noisy after the work was done.** When the Lead's long turn ended, Band delivered the messages queued
  during the run. The Lead dismissed the old reports, answered the 16 old check-ins one by one (01:50 to 01:55), then the 13
  that arrived every half hour until 08:08. The team paused the routine at 08:15. No commit was made in that time.
- **Watchdog outside Band.** `setup/watchdog.py` could start the same routine early if the Lead was idle for more than 10
  minutes. It never fired: `setup/watchdog.log` has two lines, the start and the exit on `stage-4-locked`.
- **Host load.** A camera program of the team owner, written in Python and unrelated to the run, used 5 to 8 of 16 cores during
  the stage 3 measurements. The Verifier recorded it in its fifth stage 3 verdict (`ada8bad0`, 22:07:54) as an external Windows
  `python` process at about 8.2 cores. The verdict went to the Lead and named a retest once the load clears as one option. The
  owner closed the program at about 22:10 and posted nothing in the room. The next check (`1301b9ab`, PASS at 22:46:03, on a new
  revision) ran on the freed host, so part of the latency drop comes from that, not from the code.
- **Builder quota.** Codex gave 00:24 as the reset time. By then Reserve owned stage 4, and the Builder did no more work.
  `usage.json` shows its last entry at 23:37:41: a room message woke the seat, and the turn failed on the same quota within a
  second, with no new tokens.
- **Five blocks on one requirement.** The Lead's mandate says to record a blocker and move on after three. The Lead kept the
  item open instead, and the sixth check passed.
- **Verifier adapter.** The Antigravity seat runs through a small pass-through, `setup/agy_shim.py`. It answers the start
  handshake in time, because the server needs about 20 s to start, and fixes the working directory. It does not touch prompts
  or answers.
- **72 of the Verifier's 737 model calls ran on the wrong model.** The adapter holds the first prompt until the session is ready
  and then releases it together with the model choice. In 3 of 8 sessions the prompt won, so the first turn ran on Antigravity's
  default, `gemini-4-neon`, and the seat went back to `gemini-helium` on the next turn. We found this in the token
  records after the run. One verdict was written in such a turn: BLOCKED on `1fef1a6`, at 20:18. No PASS was. Nobody
  changed the adapter during the run. The fix is to wait for the answer to the model choice before sending the prompt.
- **Before the dispatch.** Each seat was woken once in a separate test room to confirm it had its mandate. Those sessions were
  wiped.
- **During the run, outside the room.** At 17:45, eight minutes after the dispatch, the team detached a leftover test-room session
  of the Strategist. The Strategist's first work item came at 22:47.
- **The Verifier read some source code.** Its mandate says not to read the implementation to decide. It did look at parts of
  `stage-3/server.py` and `stage-4/server.py` while checking (for example `cdad3d29`, `221e677d`). It changed no product code.
- **Band outage.** Around 18:13 to 18:20 the Band service returned HTTP 500 and 502.
- **Not our first run.** We rehearsed the factory in earlier runs and submitted one of them (R5) before the deadline was
  extended. R7 started from a fresh room, an empty repository and empty memory, and replaces it.

## Defects found after the run

Reviews of the finished repository found these. The shipped checks pass with them, and our Verifier missed them. The code is
submitted as the seats left it.

- **Slow plans on stages 1 and 2 under stress.** The sizes are inside the spec's data limits, the overlap is extreme. We loaded N deployments on one package, N releases and N advisories that all
  match, so N × N open exposures, in Docker with 2 CPUs and 3 GB. The limit is 1 s.

  | N | Stage 1 | Stage 2 | Stages 3 and 4 |
  |---:|---:|---:|---:|
  | 60 | 0.5 s | 0.07 s | 0.03 s or less |
  | 100 | 2.5 s | 0.3 s | 0.03 s or less |
  | 200 | 19.7 s | 2.3 s | 0.04 s or less |

- **Stage 4 loses history from a stage 3 export.** After the import, `as_of` for a day before the last imported one is refused
  with 422. Stage 3 answers the same question correctly.
- **An error closes the connection without notice, on all four stages.** After a 401, 403, 404, 422 or a reused
  idempotency key the server closes the connection
  but sends no `Connection: close`. A client that reuses the connection can lose its next request. Reproduced on every stage.
- **Import trusts a recomputed checksum, on all four stages.** An export with its day changed to -3 and its checksum recomputed is
  accepted with 204. The spec asks for 422. With the old checksum it is refused correctly.
- **Import fails on a malformed `format`, on stages 3 and 4.** If `format` is a JSON array, the service raises a `TypeError` and
  drops the connection instead of answering 422. It keeps running.

## How the factory evolved

| Run | Result | What we changed after it |
|---|---|---|
| R3 | stages 1-2 in 3 h 23 min | rehearsal, earlier mandates |
| R4 | 4 of 4 stages, about 7 h | rehearsal; lock-tag gate and half-limit latency gate already in place |
| R5 | 4 of 4 stages, 32 h 17 min | in R5 the Strategist worked on every stage. For R7 we kept it to stages 3 and 4, to save time (this cost us the score of stages 1 and 2); five seats spread over four harnesses |
| R6 | stopped | the mandates had not been attached to the seats, so the Lead ended its turn and nothing woke it. Before R7 we woke every seat in a test room and checked that its mandate was in the session |
| **R7 (submitted)** | **4 of 4 stages, 8 h 12 min** | |

| | R5 | R7 |
|---|---|---|
| Harnesses | OpenCode ×4, Codex | OpenCode ×2, Codex, Antigravity, Claude Code |
| Strategist candidates kept | none | one on stage 3, one on stage 4 |
| Reserve | came up read-only, answered NOT RUN | finished the stage 3 fix and wrote stage 4 |

## Cost and usage

Four monthly subscriptions, $70 a month at list price. No pay-per-token API and no other paid service.

| Plan | List price | Seats |
|---|---:|---|
| OpenCode Go | $10 | Lead, Reserve |
| ChatGPT, through Codex | $20 | Builder |
| Claude, through Claude Code | $20 | Strategist |
| Google, through Antigravity | $20 | Verifier. We pay about $8 a month, on a discounted yearly plan |

The plans are not billed per run, so there is no dollar figure for R7 alone. The plans are also used for our other work.

Token counts come from each seat's own session store. Input excludes cache reads. `usage.json` holds the Codex and Claude Code
seats, as `harness usage` counts them. The Verifier's row is summed by `setup/agy_usage.py` from Antigravity's conversation
database, 737 calls. The database does not name its fields, so the script says how we read them.

| Seat | Input | Output | Reasoning | Cache read |
|---|---:|---:|---:|---:|
| Lead | 2,671,600 | 151,405 | 52,317 | 102,617,276 |
| Builder | 466,533 | 113,841 | 22,536 (part of output) | 146,811,124 |
| Strategist | 150, plus 290,638 cache writes | 63,180 | not reported | 7,732,868 |
| Reserve | 550,314 | 70,944 | 100,683 | 26,350,952 |
| Verifier | 6,948,393 | 734,669 | 227,529 (part of output) | 87,397,130 |

## Reproduce, and reuse for another problem

1. Versions: Band 0.6.3, OpenCode 2.6.6, Codex CLI 0.179.0, Antigravity 1.6.1, Claude Code 2.1.354, Docker 29.7.2, WSL 2 with
   Ubuntu 24.04, Python 3.12.3 for the event harness, Git 2.43.
2. Create five Band seats with the harness and model from the table, each with its own config home and empty memory. Load the
   seat's file from `mandates/` as its only standing instructions. `setup/` has our launchers and configs; change the paths and
   supply your own keys.
   The Verifier's adapter needs one file that is not here: `agy_init_result.json`, next to `agy_shim.py`. It is the `result` object
   of the Antigravity ACP server's own answer to `initialize`; record it once from your own installation. The adapter ran on
   Python 3.14, and its paths are ours.
3. Context: OpenCode `"compaction": {"auto": true, "buffer": "60%"}`, Codex `model_context_window = 400000`, Claude Code
   `CLAUDE_CODE_AUTO_COMPACT_WINDOW=400000`.
4. Before the dispatch, wake every seat in a test room and check that its mandate is in the session (missing mandates stopped
   R6) and that it can write and commit (a read-only seat cost us 1 h 20 min in R5). Then wipe those sessions.
5. Create a fresh room and an empty result repository. Post one message to the Lead with the repository, the spec files, the
   order of work and the checker command. Ours is `66a29288` in `room.json`. Give no instructions after it.
6. Done means: a `stage-N-locked` tag for every stage, each on a revision with a FINAL PASS, and the Lead's report in the room.
7. Check it: `python -m harness run --track <track> --repo <clean clone> --all --mode isolated --out <dir>`.

The mandates describe roles, not this problem. For another problem, change only the dispatch message.

## What we would change next

- Fix the defects above, and add a stress case, a reused connection and altered imports to the Verifier's checks.
- Put the Strategist back on stages 1 and 2, with one candidate each. Leaving it out cost us the score of both.
- Stop the check-in routine as soon as the last stage is locked.
- Give the Lead a way to read its inbox during a long turn, so queued messages do not arrive after the work is over.
- Say in the Lead's mandate how it learns that a seat's quota is back.
- Measure on an idle host from the first check. Our stage 3 gate was partly measuring somebody else's program.
