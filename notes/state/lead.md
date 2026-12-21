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
- Stage 1: PASSED and LOCKED. Final PASS revision 48126b1b70d0e82dd2e42ced18f4e19bd9d46569; tag stage-1-locked at 48126b1b70d0e82dd2e42ced18f4e19bd9d46569.
- Stage 2: builder implementation f6617070312f9b63222aa96d43f17b84cd0f4ed7 -> verifier BLOCKED (POST /plans 529-569 ms > 500 ms half-limit at max volume). Builder fix f67485faf1ee36042f649ab6127581a5dd2d245f -> verifier baseline recheck PASS (14/14 twice, slowest 144.712/181.204 ms, official checker Stage 2 12/12, UI 7/7, Stage 1 regression expected ecosystem diffs). Integration branch stage-2-integrated created from verifier notes b94f4d92eaf5bfafe75fa6dee6c3842e9ef130c4 + builder fix f67485fa + lead notes commit. Next: ask verifier for final PASS on integrated revision, then fast-forward main and tag stage-2-locked.
- Stages 3-4: locked, not opened.

## Decisions
- Stage 1 prep merged fast-forward from stage-1-prep into main (lead merge).
- Builder implements stage-1/ only; no strategy candidates on stages 1-2.
- Stage 1 integrated revision ebcae38babc0e443fc6045b165143872a23c5260 + verifier final notes commit 48126b1b70d0e82dd2e42ced18f4e19bd9d46569 passed final verdict; main fast-forwarded to 48126b1b... and tagged stage-1-locked (both hashes equal).
- Non-blocking NOTE S1-066 export checksum kept as-is.
- Stage 2 work order: verifier prep first; builder copies stage-1/ to stage-2/ and implements; verifier baseline verdict; verifier final verdict on integrated revision; ff main and tag stage-2-locked. No strategist record on Stage 2.
- Stage 2 BLOCKED finding routed to builder for targeted latency fix; recheck PASS on f67485faf1ee36042f649ab6127581a5dd2d245f. Verifier verdict notes branch stage-2-verdict b94f4d92eaf5bfafe75fa6dee6c3842e9ef130c4 was based on old product commit, so lead merged fix f67485fa into integration branch stage-2-integrated (product files identical to f67485fa; only notes differ).
