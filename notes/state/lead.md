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
- Stage 1: builder implementation d0c9d6e2cbcfaf832a59a037e39a3be1b10af100; verifier baseline verdict PASS posted (official checker stage 1 pass 8/8, independent suite 22/22 twice, slowest 97.73 ms, SIGKILL durability and 50 concurrency passed). Verifier notes branch stage-1-verdict 75e02458fd0140bfd2f8b34a93491fb4bda6eed0 merged into integration branch stage-1-integrated with lead notes update. Next: ask verifier for final PASS on the integrated revision, then fast-forward main and tag stage-1-locked.
- Stages 2-4: locked, not opened.

## Decisions
- Stage 1 prep merged fast-forward from stage-1-prep into main (lead merge).
- Builder implements stage-1/ only; no strategy candidates on stages 1-2.
- Stage 1 integrated revision prepared on branch stage-1-integrated (base 75e02458fd0140bfd2f8b34a93491fb4bda6eed0 + lead notes commit); final verdict requested before main fast-forward and stage-1-locked tag.
