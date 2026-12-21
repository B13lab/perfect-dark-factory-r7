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
