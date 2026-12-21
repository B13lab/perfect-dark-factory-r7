# Verifier state

- **Task:** Stage 2 baseline recheck verdict on `f67485faf1ee36042f649ab6127581a5dd2d245f`
- **Branch:** `stage-2-verdict` (branched from `f6617070312f9b63222aa96d43f17b84cd0f4ed7`; `stage-1/`, `stage-2/`, `stage-2-impl`, and `main` untouched)
- **Last verified revision:** `f67485faf1ee36042f649ab6127581a5dd2d245f` (`stage-2-impl`)
- **Verdict:** **PASS** (Stage 2 baseline recheck)
- **Latency gate (`S2-046` / `S1-008`, `500 ms` half-limit / `1.0 s` hard limit):**
  - Run 1 (`verify-s2-f67485fa-run1`): `14/14` PASS, `loss=162670552`, `requests_timed=12559`, slowest **`144.712 ms`** (`POST /plans`, HTTP 201), `over_0.5s=0`, `over_1.0s=0`.
  - Run 2 (`verify-s2-f67485fa-run2`): `14/14` PASS, `loss=162670552`, `requests_timed=12559`, slowest **`181.204 ms`** (`POST /plans`, HTTP 201), `over_0.5s=0`, `over_1.0s=0`.
  - Per-endpoint max ms (Run 2): `POST /plans` `181.20`, `POST /deployments/{id}/scans` `39.41`, `POST /advisories` `30.64`, `GET /summary` `26.08`, `GET /exposures` `19.06`, `POST /releases` `17.14`, `POST /advisories/{id}/exploited` `16.38`, `POST /freezes` `6.85`, `POST /yanks` `6.41`.
- **Other checks:**
  - Official checker (`--stage 2 --mode isolated`, run_id `519de96b5a2c44a78cb8f1ea36ae362f`): `state: completed`, Stage 1 `8/8` pass, Stage 2 `12/12` pass, Stage 3 probe `fail` (`0/6`, `overshoot: null`).
  - No-network smoke check (`--network none`): `/health` and `/dashboard` HTTP 200 (`NONET_OK 200 200`).
  - `notes/verify_stage2_ui.py` (Playwright Chromium in `df-harness-runner`): `7/7` PASS, `off_origin_requests: []`, `page_errors: []`, 15 expected 401/403 console errors only, zero horizontal overflow (`1280x720` and `390x844`), keyboard Tab/Enter/Space pass, contrast `14.55:1` / `7.76:1`, 9 screenshots in `C:\df\r7\work\ui-s2-f67485fa\` (dimensions verified; pixel-raster viewing unavailable in ACP bridge).
  - `notes/verify_stage1.py --mode functional`: `14/18` PASS; 4 expected diffs are strict Stage 1 shape checks without `"ecosystem": "plain"`.
  - Repo hygiene: `stage-1/` identical to `stage-1-locked`; no `stage-3/` or `stage-4/`.
- **Non-blocking NOTE retained:** `S1-066` unkeyed SHA-256 export checksum.
- **Open items:** None blocking Stage 2.
- **Next action:** Lead prepares the integrated revision for final Stage 2 verdict, fast-forwards `main`, and applies the `stage-2-locked` tag gate.
