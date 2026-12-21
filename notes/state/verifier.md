# Verifier state

- **Task:** Stage 3 prep (requirements registry, checks, grader contract, private loss scorer) on `stage-3-prep`
- **Branch:** `stage-3-prep` (branched from `838ae58a1d4c1a1358724f5755fafb0ff4b80a82` / `main`)
- **Stage status:** Stage 1 locked (`48126b1b70d0e82dd2e42ced18f4e19bd9d46569`), Stage 2 locked (`b8ad97289383f2e3b855213af95afe357f254653`), Stage 3 prep complete (no `stage-3/` code yet).
- **Artifacts added:**
  - `notes/requirements.md`: Stage 3 registry (`S3-001`..`S3-045`) + Stage 3 grader contract verified from `~/darkfactory/starfield/challenges/exposure/test/{world_3.py,stage_3/test_sample.py,conftest.py}`.
  - `notes/verify_stage3.py`: independent pure-stdlib black-box suite (`functional`, `upgrade`, `concurrency`, `durability`, `volume`, `all`).
  - Private loss scorer/generator: `C:\df\r7\work\scorer-s3\score_stage3.py` (outside repo, verifier-only; 4 full-size profiles `standard`, `shared`, `staggered`, `dense_deps` with disjoint `validation` and `held_out` seed sets).
- **Checks run:** `python -m py_compile` on both scripts + unit sanity checks on `compute_tops`, `slot_cost`, `in_range`, `version_key`.
- **Stage 3 candidate budget:** 0 before baseline PASS; after baseline PASS, up to 2 strategist candidates (1 hour each), evaluated individually on `validation` set and once on `held_out` set after freeze.
- **Open items:** None for prep.
- **Next action:** Lead merges `stage-3-prep` into `main`, then hands Stage 3 implementation to the builder to copy `stage-2/` to `stage-3/` and extend it.
