# Decisions

## Stage 1
- Work order: verifier prepares requirements registry and checks before any code; builder implements stage-1/ from the verifier's prep revision; verifier gives baseline verdict on the committed builder revision. No strategy candidates on stages 1 and 2 (candidate budget: zero).
- Verifier commits prep work on branch `stage-1-prep` and reports the full SHA; lead fast-forwards main to the prep revision so the builder starts from a fixed revision containing `notes/requirements.md`.
