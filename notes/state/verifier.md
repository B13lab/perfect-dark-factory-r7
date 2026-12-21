# Verifier state

- **Task:** Stage 3 baseline recheck verdict on `1fef1a69f9ac0d32415a400a283b91294e90fef3` (`stage-3-impl`)
- **Branch:** `stage-3-verdict-1fef1a69` (branched directly from `1fef1a69f9ac0d32415a400a283b91294e90fef3`; `stage-1/`, `stage-2/`, `stage-3/`, `stage-3-impl`, `stage-3-verdict`, and `main` untouched)
- **Last verified revision:** `1fef1a69f9ac0d32415a400a283b91294e90fef3`
- **Verdict:** **BLOCKED** (Stage 3 baseline recheck)
- **Blocking defect:** `S3-043` / `S1-008` ? `POST /plans` still exceeds the `500 ms` verifier half-limit gate under Stage 3 max volume in Run 1 and sits right at the boundary in Run 2 (`notes/verify_stage3.py` from `828fcdf`, `--mode all`, fresh container `--cpus 2 --memory 3g`, seed `20261223`):
  - **Run 1 (`C:\df\r7\work\verify-s3-1fef1a69-run1\verify-stage3-all.json`):** `9/10 PASS`, `volume_180d_stage3_and_timing` **FAIL** ? slowest **`619.914 ms`** (`POST /plans`, day 161), **`over_0.5s=1`**, `over_1.0s=0`, `loss=1481679137`, `requests_timed=8689`.
  - **Run 2 (`C:\df\r7\work\verify-s3-1fef1a69-run2\verify-stage3-all.json`):** `10/10 PASS` ? slowest **`482.617 ms`** (`POST /plans`, day 177; `482.0 ms` by day 140), `over_0.5s=0`, `over_1.0s=0`, `loss=1481679137`, `requests_timed=8689`.
  - Other endpoint max ms (Run 1 / Run 2): `GET /deployments/{id}?as_of` `80.28` / `169.98`, `GET /summary?as_of` `103.82` / `100.67`, `GET /exposures?as_of` `80.51` / `69.55`, `POST /deployments/{id}/scans` `59.31` / `59.66`, `POST /advisories` `51.92` / `46.57`, `GET /summary` `45.06` / `29.50`, `POST /releases` `36.83` / `42.47`, `GET /exposures` `34.98` / `35.70`, `POST /freezes` `9.24` / `9.38`, `POST /yanks` `9.17` / `7.46`, `POST /advisories/{id}/exploited` `8.51` / `7.74`.
- **Passing checks:**
  - Official checker (`--stage 3 --mode isolated`, run_id `16d30982d0c849a3b5c1ac13a72dba5e`, report `C:\df\r7\work\checks\s3-1fef1a69\report.json`): `state: completed`, Stage 1 `8/8`, Stage 2 `12/12`, Stage 3 `6/6`, Stage 4 probe `fail` (`0/6`, `overshoot: null`), `claimed_stage: "3"`.
  - No-network smoke check (`--network none`): `/health` and `/dashboard` HTTP 200 (`NONET_OK 200 200`).
  - `notes/verify_stage3.py` (from `828fcdf`): `functional` **`6/6 PASS`**, `upgrade_from_stage2_export` **PASS**, `concurrency_50_stage3` **PASS**, `durability_sigkill_stage3` **PASS** in both Run 1 and Run 2.
  - Dashboard UI regression (`notes/verify_stage2_ui.py`): **`7/7 PASS`** (`C:\df\r7\work\ui-s3-1fef1a69\verify-stage2-ui.json`, 9 screenshots, `off_origin_requests: []`, `page_errors: []`; pixel-raster viewing unavailable in ACP bridge).
  - Stage 2 regression (`notes/verify_stage2.py --mode functional`): `9/10 PASS` (`C:\df\r7\work\verify-s2-on-s3-1fef1a69\verify-stage2-functional.json`; 1 expected Stage 2 dict-equality diff lacking `"requires": []`).
  - Repo hygiene: `stage-1/` vs `stage-1-locked` empty; `stage-2/` vs `stage-2-locked` empty; no `stage-4/`.
- **Non-blocking NOTE retained:** `S1-066` unkeyed SHA-256 export checksum.
- **Open items:** Further optimize `POST /plans` hot path on Stage 3 max volume so both independent runs stay comfortably below `500 ms` with solid headroom (currently `619.914 ms` Run 1 / `482.617 ms` Run 2 on days 140?177). Private loss scorer (`S3-044`) remains deferred until baseline PASS. Zero `r7-verifier-*` containers remain.
- **Next action:** Lead routes `S3-043` (`POST /plans` latency margin/failure on day 161) back to builder for further optimization, then requests Stage 3 baseline recheck.
