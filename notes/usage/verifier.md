# Verifier usage log

| Date | Work item | Notes |
|---|---|---|
| 2026-12-21 | Stage 1 prep | Inspected `~/darkfactory/starfield/harness` and `stage_1/test_sample.py`/`world_1.py` in WSL `Ubuntu-24.04` (did not open stages 2-4); authored `notes/requirements.md` (`S1-001`..`S1-069` + grader contract) and `notes/verify_stage1.py` (syntax-checked); committed on `stage-1-prep` (`90f0b8ef60bfec283f9285be37506a1c0392a000`). |
| 2026-12-21 | Stage 1 baseline verdict | Clean clone of `d0c9d6e2cbcfaf832a59a037e39a3be1b10af100`; ran official isolated checker once (8/8 pass, ~12s, stage-2 probe fail); ran `notes/verify_stage1.py --mode all` twice (~146s each, 22/22 pass, slowest `86.13 ms`/`97.73 ms`, `loss=1725613142`); ran black-box export tamper probe; cleaned up `r7-verifier-s1-svc` and image. |
| 2026-12-21 | Stage 1 final verdict | Verified empty diff on `stage-1`..`stage-4` between `d0c9d6e2cbcfaf832a59a037e39a3be1b10af100` and `ebcae38babc0e443fc6045b165143872a23c5260`; referenced prior baseline PASS reports without rerunning full suite; committed final verdict notes on `stage-1-final`. |
