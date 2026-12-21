# Verifier state

- **Task:** Stage 2 final verdict on integrated revision `6433405727715c3407cd4a9809bc244d1a3c313f` (`stage-2-integrated`)
- **Branch:** `stage-2-final` (branched from `6433405727715c3407cd4a9809bc244d1a3c313f`; `stage-1/`, `stage-2/`, stages 3–4, and `main` untouched)
- **Last verified product revision:** `f67485faf1ee36042f649ab6127581a5dd2d245f` (`stage-2-impl`, baseline recheck **PASS**, notes commit `b94f4d92eaf5bfafe75fa6dee6c3842e9ef130c4`)
- **Final Stage 2 verdict:** **PASS** (notes-only diff relative to `f67485faf1ee36042f649ab6127581a5dd2d245f`: `git diff --stat f67485fa..64334057 -- stage-1 stage-2 stage-3 stage-4` is empty; `git diff --stat stage-1-locked..64334057 -- stage-1` is empty)
- **Referenced baseline recheck evidence (no full rerun):**
  - Official checker (`--stage 2 --mode isolated`, run_id `519de96b5a2c44a78cb8f1ea36ae362f`): `state: completed`, Stage 1 `8/8` pass, Stage 2 `12/12` pass, Stage 3 probe `fail` (`0/6`, `overshoot: null`). Report: `C:\df\r7\work\checks\s2-f67485fa\report.json`.
  - No-network smoke check (`--network none`): `/health` and `/dashboard` HTTP 200 (`NONET_OK 200 200`).
  - `notes/verify_stage2.py` (from `de242071e060655f3417f0c6519e96b0f111660c`, `--mode all`, 2 runs, seed `20261222`):
    - Run 1 (`C:\df\r7\work\verify-s2-f67485fa-run1\verify-stage2-all.json`): `14/14` PASS, `loss=162670552`, `requests_timed=12559`, slowest **`144.712 ms`** (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`.
    - Run 2 (`C:\df\r7\work\verify-s2-f67485fa-run2\verify-stage2-all.json`): `14/14` PASS, `loss=162670552`, `requests_timed=12559`, slowest **`181.204 ms`** (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`.
  - `notes/verify_stage2_ui.py` (`C:\df\r7\work\ui-s2-f67485fa\verify-stage2-ui.json`): `7/7` PASS, `off_origin_requests: []`, `page_errors: []`, zero horizontal overflow (`1280x720` and `390x844`), keyboard Tab/Enter/Space pass, contrast `14.55:1` / `7.76:1`, 9 screenshots (dimensions verified; pixel-raster viewing unavailable in ACP bridge).
  - `notes/verify_stage1.py --mode functional`: `14/18` PASS (4 expected diffs due to `"ecosystem": "plain"`).
- **Non-blocking NOTE retained:** `S1-066` unkeyed SHA-256 export checksum.
- **Open items:** None blocking Stage 2. Zero `r7-verifier-*` containers remain.
- **Next action:** Lead fast-forwards `main` to this `stage-2-final` commit and applies the `stage-2-locked` tag gate.
