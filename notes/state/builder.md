# Builder state

Task: Stage 3 planning latency fix on branch `stage-3-impl`.
Last verified revision: source in accompanying commit based on `1fef1a69f9ac0d32415a400a283b91294e90fef3`. Corrected functional checks passed 6/6. Two cold 180-day volume runs passed, with maximum plan latency 486.09 ms and 428.244 ms and unchanged loss 1481679137.
Open items: independent verifier verdict. The first volume run was only 13.91 ms under the gate, so timing margin remains narrow and the requested sub-400 ms target was not achieved. The inherited Stage 1 checksum provenance limitation remains.
Next action: lead hands this revision and timing results to the verifier for recheck.

Model: teams own deployments; deployments have current scan and configuration. Releases and advisories are feed records. An exposure exists for each matching deployment/advisory pair, retaining its opening day while the match persists. Plans select upgrades without changing scans. Caller identities own rotating tokens and idempotency records. Accepted commands advance the logical day; reset/import replace state atomically.

Stage 2 model: a package is an ecosystem/name pair; each ecosystem determines version validity and equality. A release may be yanked; a deployment may have multiple inclusive freezes. Plans consume an individual slot for each plain upgrade or a shared slot for each other ecosystem/package/equivalent target version. Stage 1 imports add plain ecosystem to current state while preserving completed responses verbatim. The dashboard reads summary and exposures using an ops token.

Planning now caches parsed versions and advisory/target compatibility within each individual request; all caches are discarded after the plan, and slot availability is still evaluated as the plan is built.

Stage 3 model: releases define directed same-ecosystem requirement edges with version bounds. Current scans define graph vertices; roots have no incoming requirement edge. Plans choose compatible simultaneous upgrades, respecting both incoming and outgoing requirements. End-of-day views use the state after all accepted writes for a day; imported older data has a history floor at import day.
