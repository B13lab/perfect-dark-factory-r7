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

## Stage 4 Strategist Candidate Measurements (`stage-4-cand-eval`, non-final)
- **Baseline:** `df37dff9ec4a77d55c88b9dc2bc6b45280766e0c` / verifier notes `b8bf7204cd73473f3b4380d5f05a27840922444b` (`validation` `TOTAL_LOSS=9392131379`, max `314.328 ms`, `POST /plans` max `249.88 ms`, `over_0.5s_total=0`; `held_out` NOT run).
- **Cand 1 (`fd4feca61ecfd9459fe6264b4b0d1ab9e8fd6170`, code `5a25062bcc9a09f156060d004f0f2f8065655be4`, unit value + `ptr` restart):** S4 functional `7/7 PASS`, S3 functional `6/6 PASS`, smoke `200/200`; `validation` (`n=5`, idle host, fresh `--cpus 2 --memory 3g` container per profile): **`TOTAL_LOSS=7337953526`** (`-2054177853 ± 836883340 SE`, **`-21.87%`**, wins `5/5`); mean delta `-410835571 ± 167376668 SE` (`|mean|/SE=2.45`, **>2 SE**); leave-best-out (drop `shared`, `-1063559351`) mean `-247654626 ± 48078549 SE` (`|mean|/SE=5.15`); max `POST /plans=267.73 ms` (`dense_deps`), overall max **`269.735 ms`** (`staggered`), **`over_0.5s=0`**, **`over_1.0s=0`**. (Minor note: unused `group_value` loop in `make_plan`.)
- **Cand 2 (`3da2d02b73c82ec774541e407b4600e688d9802c`, code `ab4d6205f9714370e9884feccf953109e6b795f4`, group value + `ptr` restart):** S4 functional `7/7 PASS`, S3 functional `6/6 PASS`, smoke `200/200`; `validation` (`n=5`, idle host, fresh `--cpus 2 --memory 3g` container per profile): **`TOTAL_LOSS=6908330843`** (`-2483800536 ± 810598073 SE`, **`-26.45%`**, wins `5/5`); mean delta `-496760107 ± 162119615 SE` (`|mean|/SE=3.06`, **>2 SE**); leave-best-out (drop `shared`, `-995351196`) mean `-372112335 ± 133826395 SE` (`|mean|/SE=2.78`); **breaches 500 ms half-limit** on `dense_deps` (**`POST /plans=502.157 ms`**, `over_0.5s=1`, `over_1.0s=0`).
- **Head-to-head (`Cand 2 - Cand 1`):** `-429622683 ± 548008657 SE` (`-5.85%`, Cand 2 wins `2/5`, **`|mean|/SE=0.78`**, NOT >2 SE; Cand 1 wins `shared`, `staggered`, and `dense_deps`).
- **Cleanup:** Zero `r7-verifier-*` containers or images remain.
- **Next action:** Lead decides integration (Cand 1 passes >2 SE and latency gate cleanly; Cand 2 breaches 500 ms on `dense_deps` and is not significantly ahead of Cand 1) and requests final Stage 4 verification + single `held_out` run after freeze.
