# Reserve usage log

- Item: Stage 3 latency-fix takeover (stage-3/server.py).
- Model: muse-ember-1.1 (OpenCode Go), effort high.
- Compute: ~8 cold 180-day volume runs (~3 min each) plus functional/
  concurrency/durability suites and offline cProfile replays of the
  day-139 plan against exported state (C:\df\r7\work\state139.json).
  Containers used: r7-reserve-s3 (port 19761), r7-reserve-s3-prof
  (throwaway). All removed after use.
- Notable experiments discarded: heap-based dirty-candidate scheduling
  (warm 580 ms vs 226 ms for rescan loop — reverted before commit).
- Item: Stage 3 timing optimization continuation on 4e56dde8 (stage-3/server.py).
- Model: muse-ember-1.1 (OpenCode Go), effort high.
- Compute: 2 instrumented profile volume runs + 4 final-code volume runs
  (~2 min each) plus functional/upgrade/concurrency/durability suites.
  Containers used: r7-reserve-s3 (port 19761), r7-reserve-s2up (19764),
  r7-reserve-prof/prof2 (throwaway profile copies). All removed after use.
  Output dirs under C:\df\r7\work\reserve-s3-opt* and reserve-prof*.
- Item: Stage 4 implementation (stage-4/server.py), takeover from locked
  Stage 3 because Builder is out of quota.
- Model: muse-ember-1.1 (OpenCode Go), effort high.
- Compute: verify_stage4 functional/concurrency/upgrade/durability +
  180-day volume (~100 s), verify_stage3 functional/upgrade/volume
  (~111 s, loss 1472772836), verify_stage2 functional, and the official
  checker `--stage 4 --mode isolated` (all stages pass). Containers:
  r7-reserve-s4-svc (:19041), r7-reserve-s3prev-svc (:19042),
  r7-reserve-s2prev-svc (:19043); all removed after use. Output dirs
  under C:\df\r7\work\verify-s4-*, verify-s3-on-s4-*, checks\s4-r1.
- Item: Stage 4 S4-039 fix (stage-4/server.py, seq==0 guard for
  IMPORTED_OPENED in recompute_pair and interval_opened).
- Model: muse-ember-1.1 (OpenCode Go), effort high.
- Compute: targeted repro (C:\df\r7\work\repro_s4_039.py) + verify_stage4
  functional/upgrade/durability + official checker `--stage 4`
  (checks\s4fix-r1, stages 1-4 pass). Containers r7-reserve-s4fix-svc
  (:19041), r7-reserve-s4fix-prev3 (:19042); removed after use.
