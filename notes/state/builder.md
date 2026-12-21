# Builder state

Task: Stage 1 Exposure implementation on branch `stage-1-impl`.
Last verified revision: working tree based on `77c1a92d482d717b35876dfe77d274c4e1683ad7`, with the Stage 1 source in the accompanying commit. Functional (18), concurrency (2), and SIGKILL durability (1) checks passed against the built image.
Open items: independent verifier verdict; volume measurement did not finish in the 25-second bounded run; official checker not run. Export integrity uses a checksum, which detects accidental changes but cannot prove that a recomputed document was actually produced by the service.
Next action: lead hands the committed revision to the verifier for a baseline verdict.

Model: teams own deployments; deployments have current scan and configuration. Releases and advisories are feed records. An exposure exists for each matching deployment/advisory pair, retaining its opening day while the match persists. Plans select upgrades without changing scans. Caller identities own rotating tokens and idempotency records. Accepted commands advance the logical day; reset/import replace state atomically.
