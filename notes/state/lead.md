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
- Stage 3: spec read in full. Next: verifier prepares Stage 3 requirements registry and checks (prep) before builder copies stage-2/ to stage-3/ and extends it. After baseline PASS, ask strategist for a record (candidate budget max 2, up to 1 hour each) before final verdict.
- Stage 4: locked, not opened.

## Decisions
- Stage 1 prep merged fast-forward from stage-1-prep into main (lead merge).
- Builder implements stage-1/ only; no strategy candidates on stages 1-2.
- Stage 1 integrated revision ebcae38babc0e443fc6045b165143872a23c5260 + verifier final notes commit 48126b1b70d0e82dd2e42ced18f4e19bd9d46569 passed final verdict; main fast-forwarded to 48126b1b... and tagged stage-1-locked.
- Non-blocking NOTE S1-066 export checksum kept as-is.
- Stage 2 work order: verifier prep first; builder copies stage-1/ to stage-2/ and implements; verifier baseline verdict; verifier final verdict on integrated revision; ff main and tag stage-2-locked. No strategist record on Stage 2.
- Stage 2 BLOCKED latency finding routed to builder; fix f67485faf1ee36042f649ab6127581a5dd2d245f passed recheck; integrated revision b8ad97289383f2e3b855213af95afe357f254653 passed final verdict; main fast-forwarded and tagged stage-2-locked.
- Stage 3 work order: verifier prep; builder copies stage-2/ to stage-3/ and implements all Stage 3 parts (requires, top-level via, plan rule 3/4 compatibility, as_of historical reads, stage-2 import compatibility); verifier baseline verdict; then strategist record (candidates measured individually, max 2, 1 hour each); then verifier final verdict on integrated revision; ff main and tag stage-3-locked.
