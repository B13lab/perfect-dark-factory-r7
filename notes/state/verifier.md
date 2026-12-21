# Verifier State

- **Active stage:** Stage 4 (prep complete; no Stage 4 product code exists yet)
- **Last locked stage:** Stage 3 (`stage-3-locked` = `dd4999ab93b9342da84f5423d273da9e262e93e5`; `main` at `ae7e3a565a1569687b94d6db8e6ae4861855b38b`)
- **Prior tags:** `stage-1-locked` = `48126b1b70d0e82dd2e42ced18f4e19bd9d46569`, `stage-2-locked` = `b8ad97289383f2e3b855213af95afe357f254653`
- **Stage 4 prep deliverables (branch `stage-4-prep`):**
  - Requirements registry & Stage 4 grader contract: `notes/requirements.md` (`S4-001`..`S4-046`)
  - Independent Stage 4 verification suite: `notes/verify_stage4.py` (functional, upgrade from Stage 3 export, 50-thread concurrency, `SIGKILL` durability, 180-day full-volume latency with `0.5 s`/`1.0 s` gates)
  - Private Stage 4 loss scorer/generator (kept outside repo): `C:\df\r7\work\scorer-s4\score_stage4.py` (5 full-size 180-day profiles: `standard`, `shared`, `staggered`, `dense_deps`, `interrupted`; disjoint `validation` and `held_out` seed sets)
- **Non-blocking NOTE retained:** `S1-066` unkeyed SHA-256 export checksum.
- **Containers / images:** Zero `r7-verifier-*` containers or images running.
