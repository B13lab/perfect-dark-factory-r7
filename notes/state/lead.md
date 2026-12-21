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
- Stage 1: PASSED and LOCKED. Final PASS revision 48126b1b70d0e82dd2e42ced18f4e19bd9d46569; main and tag stage-1-locked both at 48126b1b70d0e82dd2e42ced18f4e19bd9d46569. Official checker stage 1 pass (8/8); independent suite 22/22 twice; slowest 97.73 ms; SIGKILL durability and 50 concurrency passed.
- Stage 2: spec read in full. Next: verifier prepares Stage 2 requirements registry and checks (prep) before builder copies stage-1/ to stage-2/ and extends it.
- Stages 3-4: locked, not opened.

## Decisions
- Stage 1 prep merged fast-forward from stage-1-prep into main (lead merge).
- Builder implements stage-1/ only; no strategy candidates on stages 1-2.
- Stage 1 integrated revision ebcae38babc0e443fc6045b165143872a23c5260 + verifier final notes commit 48126b1b70d0e82dd2e42ced18f4e19bd9d46569 passed final verdict; main fast-forwarded to 48126b1b... and tagged stage-1-locked (both hashes equal).
- Non-blocking NOTE S1-066 export checksum kept as-is.
- Stage 2 work order: verifier prep first (registry + checks, including browser UI checks at desktop/phone width with screenshots and keyboard/contrast inspection), then builder copies stage-1/ to stage-2/ and implements Stage 2 changes there, then verifier baseline verdict, then verifier final verdict on integrated revision (no strategist record on Stage 2; candidate budget zero on stages 1-2), then ff main and tag stage-2-locked.
