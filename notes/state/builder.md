# Builder state

Task: Stage 2 Exposure implementation on branch `stage-2-impl`.
Last verified revision: Stage 2 source in the accompanying commit, based on `0064b277de1d540633754460a27f498bb9be8d72`. Stage 2 upgrade, concurrency and crash-restart checks passed; dashboard checks passed on desktop and phone. Nine of ten functional checks passed; the remaining check fails its own reference assertion before testing the service.
Open items: independent verifier verdict, including version-order and volume measurements. The volume check repeats the same package key, so it stops at an `already_released` refusal. Stage 1's checksum provenance limitation remains. Official checker not run.
Next action: lead hands the committed revision to the verifier.

Model: teams own deployments; deployments have current scan and configuration. Releases and advisories are feed records. An exposure exists for each matching deployment/advisory pair, retaining its opening day while the match persists. Plans select upgrades without changing scans. Caller identities own rotating tokens and idempotency records. Accepted commands advance the logical day; reset/import replace state atomically.

Stage 2 model: a package is an ecosystem/name pair; each ecosystem determines version validity and equality. A release may be yanked; a deployment may have multiple inclusive freezes. Plans consume an individual slot for each plain upgrade or a shared slot for each other ecosystem/package/equivalent target version. Stage 1 imports add plain ecosystem to current state while preserving completed responses verbatim. The dashboard reads summary and exposures using an ops token.
