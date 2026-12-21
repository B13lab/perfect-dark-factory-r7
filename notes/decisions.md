# Decisions

## Stage 1
- Work order: verifier prepares requirements registry and checks before any code; builder implements stage-1/ from the verifier's prep revision; verifier gives baseline verdict on the committed builder revision. No strategy candidates on stages 1 and 2 (candidate budget: zero).
- Verifier commits prep work on branch `stage-1-prep` and reports the full SHA; lead fast-forwards main to the prep revision so the builder starts from a fixed revision containing `notes/requirements.md`.
- 2026-12-21: verifier prep commit `90f0b8ef60bfec283f9285be37506a1c0392a000` fast-forwarded into main by lead. Builder starts Stage 1 implementation from that revision. Grader contract: build `docker build -f stage-1/Dockerfile stage-1`; run `-e PORT=8080 --cpus 2 --memory 3g` on an internal network; health `GET /health` 200 within 60 s; restart via `docker restart --signal KILL`; `Idempotency-Key` max 200 chars per spec §12 (harness docstring says 255; spec wins).
- 2026-12-21: builder Stage 1 implementation `d0c9d6e2cbcfaf832a59a037e39a3be1b10af100` received verifier baseline PASS. Verifier notes commit `75e02458fd0140bfd2f8b34a93491fb4bda6eed0` (notes only; stage-1/ unchanged) records registry statuses. Lead integrated both on branch `stage-1-integrated` with this notes commit and requested the verifier's final PASS on that exact revision; main stays at `77c1a92d482d717b35876dfe77d274c4e1683ad7` until final PASS, then fast-forward main and tag `stage-1-locked`.
- Non-blocking verifier NOTE S1-066: export uses unkeyed SHA-256 over canonical JSON; a deliberately modified export with recomputed checksum is accepted. Not blocking because upgrade fixtures import exports across containers sharing no secret. Kept as-is; no scope widening.
- 2026-12-21: Stage 1 locked. Final PASS revision `48126b1b70d0e82dd2e42ced18f4e19bd9d46569`; `main` fast-forwarded to it and tag `stage-1-locked` created on it; `git rev-parse main stage-1-locked` returned the same full hash for both.

## Stage 2
- Spec stage-2.md read in full after Stage 1 lock. Six parts: ecosystems (plain/wren/heron/crane), ecosystem version orders, shared slots for non-plain package-version upgrades, yanked releases, freezes, stage-1 export import compatibility, and the browser dashboard with required data-testid elements.
- Work order: verifier prep (requirements registry + checks) before code; builder copies stage-1/ to stage-2/ and extends; verifier baseline verdict; verifier final verdict on integrated revision; fast-forward main and tag stage-2-locked. No strategist record on Stage 2.
- Dashboard UI checks by verifier: open at desktop and phone width, save and inspect rendered screenshots, check visible/readable required elements, layout, contrast, applicable states, and keyboard use.
