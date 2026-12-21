# Verifier state

- **Task:** Stage 2 baseline verdict on `f6617070312f9b63222aa96d43f17b84cd0f4ed7`
- **Branch:** `stage-2-verdict` (branched from `f6617070312f9b63222aa96d43f17b84cd0f4ed7`; `stage-1/` and `stage-2/` untouched)
- **Last verified revision:** `f6617070312f9b63222aa96d43f17b84cd0f4ed7`
- **Verdict:** **BLOCKED** (Stage 2 baseline)
- **Blocking issue:** `S2-046` / `S1-008` half-limit latency gate (`500 ms` half of `1.0 s` stated limit) exceeded on `POST /plans` across two 180-day max-volume runs:
  - Run 1: `4` requests > `500 ms`, `0` > `1000 ms`, slowest **`529.549 ms`** (`POST /plans`, HTTP 201).
  - Run 2: `15` requests > `500 ms`, `0` > `1000 ms`, slowest **`569.011 ms`** (`POST /plans`, HTTP 201; `loss=162670552`, `reqs=12559`).
  - Per-endpoint max ms (Run 2): `POST /plans` `569.01`, `POST /deployments/{id}/scans` `149.24`, `POST /advisories` `129.25`, `GET /exposures` `127.74`, `POST /releases` `82.51`, `POST /yanks` `20.95`, `GET /summary` `16.20`, `POST /advisories/{id}/exploited` `14.10`, `POST /freezes` `6.97`.
- **Passing checks:**
  - Official checker (`--stage 2 --mode isolated`, run_id `f86dc16cfd4047728fba1d2c6aadc792`): `state: completed`, Stage 1 `8/8` pass, Stage 2 `12/12` pass, Stage 3 probe `fail` (`overshoot: null`).
  - No-network smoke check (`--network none`): `/health` and `/dashboard` HTTP 200.
  - `notes/verify_stage2.py --mode all` (after fixing wren `alpha.beta < alpha.1` order and unique `pkg_keys` in volume generator): 13/14 checks PASS identically across both runs (including version ordering, shared slots, yanks, freezes, Stage 1->2 upgrade, concurrency 50, SIGKILL durability, and all functional invariants in the 180-day volume run).
  - `notes/verify_stage2_ui.py` (Playwright Chromium in `df-harness-runner`): 7/7 PASS, `off_origin_requests: []`, `page_errors: []`, zero horizontal overflow (`1280x720` and `390x844`), keyboard Tab/Enter/Space pass, WCAG contrast 5.42:1–14.55:1 (focus ring 3.19:1), 9 screenshots saved in `C:\df\r7\work\ui-s2-f6617070\` (dimensions verified; pixel-raster viewing unavailable in ACP bridge).
  - `notes/verify_stage1.py --mode functional`: 14/18 PASS; 4 expected diffs are strict Stage 1 shape checks without `"ecosystem": "plain"`.
  - Repo hygiene: `stage-1/` identical to `stage-1-locked` (`48126b1b70d0e82dd2e42ced18f4e19bd9d46569`).
- **Non-blocking NOTE retained:** `S1-066` unkeyed SHA-256 export checksum.
- **Open items:** Optimize `POST /plans` latency under Stage 2 max volume to comfortably stay `<= 500 ms` (well below half the `1.0 s` limit), then re-verify on the new committed SHA.
- **Next action:** Lead routes `S2-046` latency defect to `@azovbp/r7-builder` for a targeted fix on a new commit, then requests Stage 2 baseline recheck.
