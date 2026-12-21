# Reserve state

- Task: Stage 3 timing optimization continuation (verifier recheck on
  4e56dde8 BLOCKED on POST /plans >500 ms under max volume). Sole active
  owner of this item.
- Branch: stage-3-impl, on top of 4e56dde8a4c9f88e2adffc9013611785f5fdc983.
  Last verified revision: this commit (stage-3/server.py only;
  stage-1/ and stage-2/ untouched).
- What changed in stage-3/server.py:
  - put() stores values by reference instead of copy.deepcopy (audited:
    stored records are never mutated in place afterwards; callers always
    replace them with fresh dicts). History copies share the same objects,
    which is safe under the same rule. This also cuts GC pressure on other
    endpoints (scans/advisories) before plans.
  - Releases snapshot maintained incrementally in put() on release/yank
    (bisect insert/delete) instead of rebuilt+reparsed at the next plan.
  - Candidate loop: per-plan cached criticality and advisory severity/
    exploited factors instead of weight() per exposure.
  - Relevant slot-group sets: incremental updates from an addition log
    (sets only grow within a plan) plus canonical integer ids, so per-plan
    failure/attempt/search memo keys hash an int instead of a frozenset.
  - Cross-plan failure memo (GLOBAL_FAILURES): a failure proven at a given
    remaining-slot budget is reused for any smaller/equal budget (search
    tree only shrinks); successes keep the exact-budget GLOBAL_ATTEMPTS key
    (a larger budget can find an earlier costlier solution first).
  - broken()/search(): original-version reqmaps cached per deployment
    (original_reqmaps) instead of repeated reqmap() lookups for owners
    running their original version.
- Verification (verify_stage3_corrected.py, seed 20261223, cold container
  r7-reserve-s3 on port 19761, image built from stage-3/Dockerfile):
  functional 6/6, upgrade (stage-2 export import) PASS, concurrency PASS,
  durability SIGKILL PASS on final code. Volume 180d: loss exactly
  1481679137 in every run. Four volume runs on final code: slowest
  POST /plans 241.9 ms (reserve-s3-opt4), 247.4 ms (opt3, before last two
  micro-opts), 283.1 ms (opt6), 278.1 ms (opt7); over_0.5s=0 in all.
  Server-side phase profile (day>=140 avg, instrumented copy): total
  109.7 -> 90.8 ms (candidates 29.5 -> 22.6, try 55.4 -> 47.2, walk rest
  24.8 -> 21.0). Other endpoint maxima in final runs: scans <=87 ms,
  advisories <=59 ms, releases <=37 ms, as_of reads <=140 ms.
  Honest caveat: this host still showed run-to-run jitter of roughly
  +/-40 ms on the slowest plan; intrinsic worst plan is now ~240-285 ms.
- Open items: verifier baseline recheck on the new committed revision
  (next seat @azovbp/r7-verifier, when lead requests it).
- Next action: none for reserve until lead/verifier respond. Do not run
  heavy benchmarks concurrently with the verifier.
