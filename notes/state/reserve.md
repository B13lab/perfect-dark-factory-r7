# Reserve state

- Task: Stage 4 work item 2 of 3 — implement the full Stage 4 Exposure
  service in stage-4/ (Reserve, because Builder is out of quota).
- Branch: stage-4-impl, from 84b49d9179d8cb5d3c682908b39c3b694c267c4d.
  Last verified revision: this commit (stage-4/ only; stage-1/, stage-2/,
  stage-3/ untouched and locked). Never merged into main.
- What changed (stage-4/server.py, stage-4/RUN.md; stage-4 copied from
  locked stage-3 and extended):
  - Advisory amendments/withdrawals with per-advisory timeline
    (advtimes): per-field ranges/severity from last amendment by moment;
    amended_day/withdrawn_day on every advisory record; 409 withdrawn
    for amend/withdraw/flag of a withdrawn advisory.
  - Late exploit `since` (validated 0..day, 409 before_publication);
    exploited uses exploited_day <= day_read in present-knowledge views.
  - Moment-ordered exposures: per-deployment scan timelines (deptimes)
    and advisory timelines; current open exposures maintained
    incrementally by recomputing affected pairs on scans
    (incl. moment neighbours of late scans) and advisory changes;
    historical/as_of/known reads recompute from filtered timelines with
    backward interval walks. fix_by = opened_day + §9 days for the
    severity on the day read; overdue/weight follow that severity.
  - Late scans up to 14 days below the highest accepted day
    (409 stale_time below; floor after legacy import also enforced);
    other writes keep strict stale_time. last_scan_day = max scan day.
  - `known`+`as_of` on GET /exposures and GET /summary, validated after
    as_of; known view uses the acceptance-sequence prefix before the
    first accepted request with day > known (reqlog of successful
    writes; each successful write gets a global seq).
  - POST /acceptances (team own/ops, idempotent): 404 unknown/other-team
    deployment, 409 not_exposed, accepted_until on exposure records,
    accepted => not overdue and weight 0, Rule 4/planner excludes
    exposures accepted on the plan day.
  - Failed upgrades need no service change (current runs come only from
    scans); planner preserved from Stage 3 final (D328f265 behaviour).
  - Export format exposure-stage-4 (incl. deptimes/advtimes/
    acceptances/reqlog/meta floor+seq+imported_opened); imports accept
    stage-1/2/3/4 documents. Legacy imports synthesise timelines at the
    floor day and preserve pre-import opened_day via imported_opened;
    after a stage-3 import, scans before the floor day are stale_time
    and known/as_of before the floor are 422.
- Verification on final code (containers r7-reserve-s4-svc :19041,
  stage-3 prev :19042, stage-2 prev :19043; all removed afterwards):
  - verify_stage4.py functional 7/7 PASS, concurrency PASS,
    upgrade_from_stage3_export PASS, durability SIGKILL PASS.
  - verify_stage4.py volume 180d PASS (99.7 s; slowest endpoint
    GET /exposures?as_of&known 157.8 ms, POST /plans 56.6 ms;
    over_0.5s=0, over_1.0s=0).
  - verify_stage3.py functional 6/6 + upgrade PASS on stage-4;
    verify_stage3.py volume PASS (slowest POST /plans 213.8 ms,
    over_0.5s=0, loss 1472772836 = locked Stage 3 final loss).
  - verify_stage2.py functional 9/10 (sole expected strict-dict diff
    in ecosystems_isolation_and_ordering, as on Stage 3).
  - Official checker `--stage 4 --mode isolated`
    (run in WSL Ubuntu-24.04, out C:\df\r7\work\checks\s4-r1):
    stage 1 pass, stage 2 pass, stage 3 pass, stage 4 pass.
- Verifier baseline verdict on 6189d30f: BLOCKED on S4-039/S4-017
  (s3_import_same_day_reopen). Fixed in this commit: IMPORTED_OPENED is
  now applied only when the opening event's seq == 0 (synthetic imported
  moment), in recompute_pair (start_seq) and interval_opened
  (result_seq); a same-day (day == floor) close+reopen after import now
  reports the reopen day.
- Verification of the fix (containers r7-reserve-s4fix-svc :19041,
  r7-reserve-s4fix-prev3 :19042; removed afterwards):
  - Repro C:\df\r7\work\repro_s4_039.py ALL PASS: stage-3 exposure
    opened_day 5 preserved after import; day-20 fixed scan closes it;
    day-20 vulnerable scan reopens at opened_day 20 on current,
    as_of=20 and as_of=20&known=20 reads.
  - verify_stage4.py functional 7/7 PASS, upgrade PASS, durability
    SIGKILL PASS.
  - Official checker `--stage 4 --mode isolated`
    (out C:\df\r7\work\checks\s4fix-r1): stages 1-4 pass.
- Open items: verifier quick recheck on this revision (S4-039).
- Next action: none for reserve until lead/verifier respond. Do not run
  heavy benchmarks concurrently with the verifier.
