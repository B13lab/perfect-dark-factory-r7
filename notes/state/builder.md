# Builder state

Task: Stage 3 Exposure implementation on branch `stage-3-impl`.
Last verified revision: Stage 3 source in accompanying commit based on `5811ceaa9da506c39136c916d6501bb36553c960`. Prepared dependency planning and crash-restart checks passed. Other prepared checks stop on expectations conflicting with the Stage 1 contract; full volume timing remains unverified.
Open items: independent verifier verdict, corrected checks and maximum-volume timing. The inherited Stage 1 checksum provenance limitation remains.
Next action: lead hands this revision and check discrepancies to the verifier.

Model: teams own deployments; deployments have current scan and configuration. Releases and advisories are feed records. An exposure exists for each matching deployment/advisory pair, retaining its opening day while the match persists. Plans select upgrades without changing scans. Caller identities own rotating tokens and idempotency records. Accepted commands advance the logical day; reset/import replace state atomically.

Stage 2 model: a package is an ecosystem/name pair; each ecosystem determines version validity and equality. A release may be yanked; a deployment may have multiple inclusive freezes. Plans consume an individual slot for each plain upgrade or a shared slot for each other ecosystem/package/equivalent target version. Stage 1 imports add plain ecosystem to current state while preserving completed responses verbatim. The dashboard reads summary and exposures using an ops token.

Planning now caches parsed versions and advisory/target compatibility within each individual request; all caches are discarded after the plan, and slot availability is still evaluated as the plan is built.

Stage 3 model: releases define directed same-ecosystem requirement edges with version bounds. Current scans define graph vertices; roots have no incoming requirement edge. Plans choose compatible simultaneous upgrades, respecting both incoming and outgoing requirements. End-of-day views use the state after all accepted writes for a day; imported older data has a history floor at import day.
