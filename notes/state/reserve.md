# Reserve state

- Task: TAKEOVER of Stage 3 latency fix (builder hit usage limit). Sole active
  owner of the item since takeover.
- Branch: stage-3-impl, on top of 68c8c8c117aa44aa43e7aa5be5c0b0e27d2a8f24.
  Last verified revision: this commit (stage-3/server.py latency work only;
  stage-1/ and stage-2/ untouched).
- What changed in stage-3/server.py beyond the builder's working-tree
  candidate: global reqmap cache (only for existing releases), global
  release-record cache, releases snapshot keyed by a mutation counter,
  lazy per-deployment originals/parsed originals, cross-plan attempt memo
  (FIFO-trimmed at 20k entries), compact candidate equivalence ids,
  identity-based failure stamps, broken() reusing the search marker,
  reqmap-based graph building in broken().
- Verification (corrected verify_stage3_corrected.py, seed 20261223):
  functional 6/6, concurrency PASS, durability SIGKILL PASS on final code.
  Volume 180d: loss exactly 1481679137 in every run. Best quiet-host run
  (reserve-s3-5): PASS, slowest POST /plans 384.7 ms (day 140), all other
  endpoints <= 118.6 ms. Repeated runs on this shared host showed sporadic
  host-wide latency spikes (scans/advisories also spiking to 170-630 ms on
  individual requests), occasionally pushing a plan over 500 ms
  (reserve-s3-6: day176 658 ms; reserve-s3-7: day119 583 ms;
  reserve-s3-8: plans 474 ms but one scan 632 ms). Intrinsic quiet-host
  plan max ~330-390 ms.
- Open items: verifier baseline recheck on the new committed revision on an
  idle host (next seat @azovbp/r7-verifier, when lead requests it).
- Next action: none for reserve until lead/verifier respond. Do not run
  heavy benchmarks concurrently with the verifier.
