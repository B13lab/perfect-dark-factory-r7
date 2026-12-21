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
