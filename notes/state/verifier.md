# Verifier State

- **Active stage:** Stage 4 (**FINAL PASS** on integrated `491e56033337810b1dabb4f9126b8469b10ef86c`; ready for `main` fast-forward and `stage-4-locked` tag)
- **Last locked stage:** Stage 3 (`stage-3-locked` = `dd4999ab93b9342da84f5423d273da9e262e93e5`)
- **Prior tags:** `stage-1-locked` = `48126b1b70d0e82dd2e42ced18f4e19bd9d46569`, `stage-2-locked` = `b8ad97289383f2e3b855213af95afe357f254653`
- **Stage 4 FINAL PASS results (`491e56033337810b1dabb4f9126b8469b10ef86c`, `stage-4/` identical to Cand 1 `5a25062bcc9a09f156060d004f0f2f8065655be4` / `b135d0c544b97b8a43cbf6520d1be6e9e4140d89`):**
  - Diff audit: `b135d0c5..491e5603` and `5a25062b..491e5603` empty on `stage-1/`–`stage-4/`; `stage-1/`–`stage-3/` empty vs locked tags.
  - Official checker (`--stage 4 --mode isolated`, `run_id=7765982fd2f94f64953344c39567c5e8`, clean clone): `completed`, `claimed_stage=4`, `highest_contiguous=4`, S1 `8/8`, S2 `12/12`, S3 `6/6`, S4 `6/6` (`leaks: 0`, `fabrications: 0`).
  - No-network smoke (`--network none`): `/health` HTTP `200`, `/dashboard` HTTP `200`.
  - `notes/verify_stage4.py`: functional `7/7`, upgrade `1/1` (vs `stage-3-locked`), `S4-039` repro `ALL PASS`, concurrency `1/1` (50 threads), durability `SIGKILL` `1/1`, volume `PASS` (`102.48 s`, `9178` reqs, slowest `164.267 ms` `GET /exposures?as_of&known`, `POST /plans` max `93.08 ms`, `over_0.5s=0`, `over_1.0s=0`).
  - Regressions: S3 functional `6/6 PASS`, S2 functional `9/10` (expected strict dict diff), UI `7/7 PASS` (9 screenshots, `off_origin_requests=[]`).
  - Prior Cand 1 `validation` scorer (product identical, `n=5` vs baseline `9392131379`): `TOTAL_LOSS=7337953526` (`-2054177853 ± 836883340 SE`, `-21.87%`, wins `5/5`, `|mean|/SE=2.45`, LBO `5.15`, max `269.735 ms`, `over_0.5s=0`). Cand 2 rejected (`dense_deps` `POST /plans=502.157 ms`, `over_0.5s=1`; `Cand 2 - Cand 1` `|mean|/SE=0.78`).
  - Single post-freeze `held_out` run (`n=5`, idle host, fresh `--cpus 2 --memory 3g` container per profile): `standard=1114462779` (`158.56 ms` plan / `263.818 ms` max), `shared=1445012793` (`209.37 ms` / `296.906 ms`), `staggered=1207055852` (`117.2 ms` / `266.644 ms`), `dense_deps=2417520329` (`319.81 ms` / `319.813 ms`), `interrupted=1578129148` (`158.43 ms` / `252.94 ms`), **`TOTAL_LOSS=7762180901`**, **`MAX_MS=319.813 ms`**, **`over_0.5s_total=0`**, **`over_1.0s_total=0`**.
- **Prior baseline PASS (`df37dff9`):** notes on `stage-4-verdict-df37dff9` (`b8bf7204`). Non-final candidate eval notes on `stage-4-cand-eval` (`e44631d1`).
- **Minor non-blocking notes:** `S1-066` unkeyed SHA-256 export checksum; unused `group_value` loop in Cand 1 `make_plan` (kept untouched to preserve measured code).
- **Containers / images:** Zero `r7-verifier-*` containers or images running.
