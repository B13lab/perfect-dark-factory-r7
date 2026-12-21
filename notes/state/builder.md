# Builder state

Task: Stage 2 plan latency fix on branch `stage-2-impl`.
Last verified revision: source in the accompanying commit, based on `f6617070312f9b63222aa96d43f17b84cd0f4ed7`. Corrected functional checks passed 10/10. Corrected 180-day volume run passed: maximum plan latency 130.41 ms, all requests below 500 ms.
Open items: independent verifier recheck. Stage 1's checksum provenance limitation remains.
Next action: lead hands the committed latency fix to the verifier.

Model: teams own deployments; deployments have current scan and configuration. Releases and advisories are feed records. An exposure exists for each matching deployment/advisory pair, retaining its opening day while the match persists. Plans select upgrades without changing scans. Caller identities own rotating tokens and idempotency records. Accepted commands advance the logical day; reset/import replace state atomically.

Stage 2 model: a package is an ecosystem/name pair; each ecosystem determines version validity and equality. A release may be yanked; a deployment may have multiple inclusive freezes. Plans consume an individual slot for each plain upgrade or a shared slot for each other ecosystem/package/equivalent target version. Stage 1 imports add plain ecosystem to current state while preserving completed responses verbatim. The dashboard reads summary and exposures using an ops token.

Planning now caches parsed versions and advisory/target compatibility within each individual request; all caches are discarded after the plan, and slot availability is still evaluated as the plan is built.
