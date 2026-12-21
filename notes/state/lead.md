# Lead state

## Job
Build the Exposure service in C:\df\r7\perfect-dark-factory (WSL: /mnt/c/df/r7/perfect-dark-factory), one stage at a time, all four stages in order.
- Stage N lives in `stage-N/`; each stage folder gets source files, a `Dockerfile` and `RUN.md`; commit nowhere else.
- When a stage passes and is locked, copy its folder to the next `stage-N/` and extend the copy.
- Official checker (WSL distro Ubuntu-24.04, always pass -d):
  `wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/darkfactory/starfield && .venv/bin/python -m harness run --track exposure --repo /mnt/c/df/r7/perfect-dark-factory --stage N --mode isolated --out /mnt/c/df/r7/work/checks/sN'`
- Raw output and measurement files go under C:\df\r7\work (outside the repository).
- Stage specs: C:\df\spec\stage-1.md .. stage-4.md. Open a stage file only when the previous stage is locked. Read current stage in full before planning; paste full text of stage into every handoff.

## Current status
- Stage 1: PASSED and LOCKED at 48126b1b70d0e82dd2e42ced18f4e19bd9d46569 (tag stage-1-locked).
- Stage 2: PASSED and LOCKED at b8ad97289383f2e3b855213af95afe357f254653 (tag stage-2-locked).
- Stage 3: PASSED and LOCKED at dd4999ab93b9342da84f5423d273da9e262e93e5 (tag stage-3-locked). Candidate 1 deferral-cost ordering kept; candidate 2 rejected for timing gate; held-out TOTAL_LOSS 7228292994, max 229.8 ms; official checker Stage 1 8/8, Stage 2 12/12, Stage 3 6/6.
- Stage 4: baseline PASS on df37dff9ec4a77d55c88b9dc2bc6b45280766e0c (implemented by Reserve; verifier notes b8bf7204cd73473f3b4380d5f05a27840922444b). Official checker Stage 1-4 pass; verify_stage4 functional 7/7, upgrade, concurrency, durability, volume 157.267/166.574 ms max, 0 over 500 ms; edge probes 8/8; Stage 3 regression 6/6; UI 7/7; baseline validation TOTAL_LOSS=9392131379. Strategist record complete: two candidates measured. Candidate 1 (unit value) wins 5/5 profiles, TOTAL_LOSS 7337953526 (-21.87%, mean delta -410835571 +/- 167376668 SE, 2.45 SE, leave-best-out 5.15 SE), max 269.735 ms, 0 over 500 ms; kept. Candidate 2 (group value) TOTAL_LOSS 6908330843 (-26.45%) but 502.157 ms POST /plans on dense_deps (over 500 ms gate), head-to-head not significant (0.78 SE); rejected. Candidate budget exhausted. Integrated revision on branch stage-4-integrated (candidate 1 tip b135d0c544b97b8a43cbf6520d1be6e9e4140d89 + lead notes commit) ready for verifier final verdict, official checker, and single held-out run.
- All four stages: stage-4 final verdict pending.

## Decisions
- Stage 1 locked at 48126b1b70d0e82dd2e42ced18f4e19bd9d46569; tag stage-1-locked.
- Stage 2 locked at b8ad97289383f2e3b855213af95afe357f254653; tag stage-2-locked.
- Stage 3 locked at dd4999ab93b9342da84f5423d273da9e262e93e5; tag stage-3-locked. Baseline 40c7f434 passed after repeated POST /plans latency BLOCKED fixes; builder hit usage limit and Reserve took over; strategist measured 2 candidates on validation, candidate 1 (-1.75% loss, passes 500 ms gate) kept, candidate 2 (-16.11% loss but 586 ms dense_deps) rejected; final PASS on integrated revision with held-out run.
- Stage 4 work order: verifier prep (registry + checks + scorer/generator for full-size cases with mid-period events and held-out set); builder copies stage-3/ to stage-4/ and implements all Stage 4 parts; verifier baseline verdict; strategist record (max 2 candidates, 1 hour each); verifier final verdict on integrated revision; ff main and tag stage-4-locked. Only last commit on main is graded; commit notes before final verdict.
