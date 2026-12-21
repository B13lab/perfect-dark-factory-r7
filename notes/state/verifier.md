# Verifier State

- **Active stage:** Stage 4 (baseline **PASS** on `df37dff9ec4a77d55c88b9dc2bc6b45280766e0c`; ready for Strategist Stage 4 candidates; `held_out` NOT run)
- **Last locked stage:** Stage 3 (`stage-3-locked` = `dd4999ab93b9342da84f5423d273da9e262e93e5`)
- **Prior tags:** `stage-1-locked` = `48126b1b70d0e82dd2e42ced18f4e19bd9d46569`, `stage-2-locked` = `b8ad97289383f2e3b855213af95afe357f254653`
- **Stage 4 baseline PASS results (`df37dff9`):**
  - Official checker (`--stage 4 --mode isolated`, `run_id=824883d023454b3abea7267e42a0a934`): S1 `8/8`, S2 `12/12`, S3 `6/6`, S4 `6/6` (`leaks: 0`, `fabrications: 0`).
  - `notes/verify_stage4.py`: functional `7/7`, upgrade `1/1`, concurrency `1/1`, durability `SIGKILL` `1/1`, volume Run 1 `PASS` (`157.267 ms` max, `over_0.5s=0`), volume Run 2 `PASS` (`166.574 ms` max, `over_0.5s=0`).
  - Extra edge probes: **`8/8 PASS`** (`s3_import_same_day_reopen` verified fixed).
  - Regressions: S3 functional `6/6 PASS`, S2 functional `9/10` (expected strict dict diff), UI `7/7 PASS` (9 screenshots).
  - Private Stage 4 `validation` baseline scorer (carried from byte-identical planner/scoring code on `6189d30f`; `held_out` NOT run): **`TOTAL_LOSS=9392131379`**, overall max **`314.328 ms`** (`over_0.5s_total=0`, `over_1.0s_total=0`).
- **Containers / images:** Zero `r7-verifier-*` containers or images running.
