# Verifier state

- **Task:** Stage 3 baseline recheck verdict on `40c7f4343641976620e269ca87717a68110c47f8` (`stage-3-impl`, Reserve further latency optimization commit)
- **Branch:** `stage-3-verdict-40c7f434` (branched directly from `40c7f4343641976620e269ca87717a68110c47f8`; `stage-1/`, `stage-2/`, `stage-3/`, `stage-3-impl`, prior verdict branches, and `main` untouched)
- **Last verified revision:** `40c7f4343641976620e269ca87717a68110c47f8`
- **Verdict:** **PASS** (Stage 3 baseline recheck; `S3-043` / `S1-008` cleared with ~2x headroom below `500 ms` half-limit gate)
- **Passing checks:**
  - Clean detached clone `C:\df\r7\work\clean-s3-40c7f434`; diff vs `4e56dde8a4c9f88e2adffc9013611785f5fdc983`: `stage-3/server.py`, `notes/state/reserve.md`, `notes/usage/reserve.md` only. Code audit of no-deepcopy `put()`, incremental `RELEASES_SNAPSHOT`, `relevant_id` int ids, and `GLOBAL_FAILURES` monotonicity clean.
  - Repo hygiene: `stage-1/` vs `stage-1-locked` empty; `stage-2/` vs `stage-2-locked` empty; no `stage-4/`.
  - No-network smoke (`--network none`): `/health` and `/dashboard` HTTP `200` (`NONET_OK 200 200`).
  - Official checker (`--stage 3 --mode isolated`, run_id `65f1de401f6140a7806c41f576cc0c3d`, report `C:\df\r7\work\checks\s3-40c7f434\report.json`): `state: completed`, Stage 1 `8/8`, Stage 2 `12/12`, Stage 3 `6/6`, Stage 4 probe `fail` (`0/6`, `overshoot: null`), `claimed_stage: "3"`, `highest_contiguous: 3`.
  - `verify_stage3_corrected.py --mode all` x2 (byte-equivalent to `828fcdf:notes/verify_stage3.py` after BOM/CRLF normalization, fresh `--cpus 2 --memory 3g` containers, idle host ~22-28% CPU, `SIGKILL` before volume, seed `20261223`):
    - **Run 1 (`C:\df\r7\work\verify-s3-40c7f434-run1\verify-stage3-all.json`):** **`10/10 PASS`**, `over_0.5s=0`, `over_1.0s=0`, slowest **`254.342 ms`** (`POST /plans`, day 131), `loss=1481679137`, `requests_timed=8689`, total volume ms `123798.59`.
    - **Run 2 (`C:\df\r7\work\verify-s3-40c7f434-run2\verify-stage3-all.json`):** **`10/10 PASS`**, `over_0.5s=0`, `over_1.0s=0`, slowest **`237.09 ms`** (`POST /plans`, day 159), `loss=1481679137`, `requests_timed=8689`, total volume ms `123512.45`.
  - Dashboard UI regression (`verify_stage2_ui_828fcdf.py`): **`7/7 PASS`** (`C:\df\r7\work\ui-s3-40c7f434\verify-stage2-ui.json`, 9 screenshots, `off_origin_requests: []`, `page_errors: []`; pixel-raster viewing unavailable in ACP bridge).
  - Stage 2 regression (`verify_stage2_de24207.py --mode functional`): `9/10 PASS` (`C:\df\r7\work\verify-s2-on-s3-40c7f434\verify-stage2-functional.json`; 1 expected Stage 2 dict-equality diff at line 339 lacking `"requires": []`).
  - **Private loss scorer baseline (`--set validation`, `--cpus 2 --memory 3g`, `C:\df\r7\work\scorer-s3-40c7f434\validation.json`; held-out unrevealed/not run):**
    - `standard`: `loss=1996199150`, slowest `169.662 ms` (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`
    - `shared`: `loss=1627028676`, slowest `162.378 ms` (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`
    - `staggered`: `loss=2399786424`, slowest `137.762 ms` (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`
    - `dense_deps`: `loss=2783258542`, slowest `302.144 ms` (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`
    - Aggregate `TOTAL_LOSS=8806272792`, `MAX_MS=302.144 ms` (`over_0.5s_total=0`, `over_1.0s_total=0`).
- **Non-blocking NOTE retained:** `S1-066` unkeyed SHA-256 export checksum.
- **Cleanup:** Zero `r7-verifier-*` containers or images remain.
- **Next action:** Lead receives baseline **PASS** verdict and aggregate validation loss numbers, and invites strategist (up to 2 optimization candidates on `validation` set; `held_out` set reserved for single run after freeze).

## Stage 3 Strategist Candidate Measurements (`stage-3-cand-eval`, non-final)
- **Baseline:** `40c7f4343641976620e269ca87717a68110c47f8` (`validation` `TOTAL_LOSS=8806272792`, max `302.144 ms`, `over_0.5s_total=0`; `held_out` untouched/unrevealed).
- **Cand 1 (`ceaff9d4313320f71b7d07d3474e5b7ee468149e`, deferral cost):** `10/10 PASS` (volume `loss=1472772836`, max `213.969 ms`); `validation` `TOTAL_LOSS=8652242770` (`-154030022 ± 44350457 SE`, `-1.75%`); mean delta `-38507506 ± 11087614 SE` (`|mean|/SE=3.47`, >2 SE); leave-best-out (`standard`) `-29910459 ± 9902118 SE` (`|mean|/SE=3.02`, stays better); largest single loss `dense_deps=2771954852`; max `354.172 ms`, `over_0.5s_total=0`.
- **Cand 2 (`14e5577dc059361f257fa58266c6c6d5a1723d97`, group value per slot):** `10/10 PASS` (volume `loss=1429950645`, max `476.958 ms`, `23 ms` headroom); `validation` `TOTAL_LOSS=7387362597` (`-1418910195 ± 405284626 SE`, `-16.11%`); mean delta `-354727549 ± 101321157 SE` (`|mean|/SE=3.50`, >2 SE); leave-best-out (`staggered`) `-284478131 ± 103256923 SE` (`|mean|/SE=2.76`, stays better); largest single loss `dense_deps=2705038885`; **breaches 500 ms half-limit** on `dense_deps` (`586.044 ms`, `over_0.5s=2`, `over_1.0s=0`).
- **Cleanup:** Zero `r7-verifier-*` containers or images remain.
- **Next action:** Lead decides integration (Cand 1 as-is, or Cand 2 / Cand 1+2 after latency reduction) and requests final Stage 3 verification + single `held_out` run after freeze.
