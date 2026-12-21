# Decisions

## Stage 1
- Work order: verifier prepares requirements registry and checks before any code; builder implements stage-1/ from the verifier's prep revision; verifier gives baseline verdict on the committed builder revision. No strategy candidates on stages 1 and 2 (candidate budget: zero).
- Verifier commits prep work on branch `stage-1-prep` and reports the full SHA; lead fast-forwards main to the prep revision so the builder starts from a fixed revision containing `notes/requirements.md`.
- 2026-12-21: verifier prep commit `90f0b8ef60bfec283f9285be37506a1c0392a000` fast-forwarded into main by lead. Builder starts Stage 1 implementation from that revision. Grader contract: build `docker build -f stage-1/Dockerfile stage-1`; run `-e PORT=8080 --cpus 2 --memory 3g` on an internal network; health `GET /health` 200 within 60 s; restart via `docker restart --signal KILL`; `Idempotency-Key` max 200 chars per spec §12 (harness docstring says 255; spec wins).
