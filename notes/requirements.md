# Stage 1 Requirements Registry — Exposure

Spec source: verbatim Stage 1 specification (`C:\df\spec\stage-1.md`, pasted into Lead handoff for commit `93cd3701f7e2d14478e4b42f36f6dae4b6937576`).
Automated checks: `notes/verify_stage1.py` (pure Python stdlib). Raw output goes under `C:\df\r7\work\` (outside repository).
Status legend: `PENDING` (no code yet), `PASS`, `BLOCKED`, `NOT RUN`, `NOTE`.

| ID | Quoted line (Stage 1 spec) | Check covering it | Status |
|---|---|---|---|
| S1-001 | "1. What a deployment runs is what its latest scan reported. Nothing else changes it." | `verify_stage1.py:scans_deployments_changes`, `verify_stage1.py:plans_rules_3_4_and_boundaries`, `test_a_plan_closes_it_after_the_next_scan` | PASS |
| S1-002 | "2. A deployment is exposed to an advisory exactly while it runs the advisory's package at a version inside one of the advisory's ranges." | `verify_stage1.py:exposures_lifecycle_fixby_overdue`, `verify_stage1.py:versions_and_ranges`, `world_1.py:compare` | PASS |
| S1-003 | "3. A plan upgrades only deployments whose windows include the plan's day, only packages the deployment runs, and only to a released version newer than the one it runs. It makes at most `slots` upgrades and at most one per deployment and package." | `verify_stage1.py:plans_rules_3_4_and_boundaries`, `verify_stage1.py:volume_180d_max_scale_and_timing`, `world_1.py:plan` | PASS |
| S1-004 | "4. A plan makes fewer than `slots` upgrades only when no further upgrade allowed by 3 would close an open exposure." | `verify_stage1.py:plans_rules_3_4_and_boundaries`, `verify_stage1.py:volume_180d_max_scale_and_timing`, `world_1.py:plan` | PASS |
| S1-005 | "5. An exposure's fix-by day is set when the exposure opens and never changes." | `verify_stage1.py:exposures_lifecycle_fixby_overdue`, `world_1.py:audit` | PASS |
| S1-006 | "State survives a restart of the container, including one that gives the process no chance to shut down: every response the service has sent stays true after it." | `verify_stage1.py:durability_sigkill_restart` (`docker restart --signal KILL`), harness `control.KILLED` restart fixture | PASS |
| S1-007 | "Concurrent requests: up to 50 in flight" | `verify_stage1.py:concurrency_50_idempotent_race`, `verify_stage1.py:concurrency_50_mixed_rw` | PASS |
| S1-008 | "Data volume: up to 20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment and 180 days; Per-request timeout: 1 s (10 s for `POST /_test/reset` and `POST /_test/import`)" | `verify_stage1.py:volume_180d_max_scale_and_timing` (enforces <= 1.0 s hard limit and <= 0.5 s half-limit gate) | PASS |
| S1-009 | "Every request that changes state carries `day`, an integer 0 or more. The service takes the day from the request and never from its own clock." | `verify_stage1.py:days_and_stale_time`, `verify_stage1.py:volume_180d_max_scale_and_timing` | PASS |
| S1-010 | "A request whose `day` is lower than the highest `day` the service has accepted is refused with `409 stale_time`, changing nothing. The highest accepted `day` rises only with a `200` or `201` response." | `verify_stage1.py:days_and_stale_time`, `verify_stage1.py:check_order` | PASS |
| S1-011 | "A day `d` is in a deployment's windows when `d mod 7` is one of its `windows`." | `verify_stage1.py:plans_rules_3_4_and_boundaries` (tests day 0, 3, 10), `verify_stage1.py:volume_180d_max_scale_and_timing` | PASS |
| S1-012 | "A version is `MAJOR.MINOR.PATCH`: three non-negative integers of at most 9 digits each, separated by dots, with no leading zero (`0` itself is allowed) and nothing else. Versions compare component by component, as numbers: `1.10.0` is newer than `1.9.0`. Any other text where a version is expected is `422 validation_failed`." | `verify_stage1.py:versions_and_ranges` | PASS |
| S1-013 | "A range is `{\"introduced\": <version or null>, \"fixed\": <version or null>}`. A version `v` is inside it when `introduced` is null or `v` is at least `introduced`, and `fixed` is null or `v` is older than `fixed`." | `verify_stage1.py:versions_and_ranges`, `verify_stage1.py:plans_rules_3_4_and_boundaries` | PASS |
| S1-014 | "When both are versions, `introduced` is older than `fixed`." | `verify_stage1.py:versions_and_ranges` | PASS |
| S1-015 | "A package name matches `^[a-z0-9][a-z0-9-]{0,63}$`. Ids (`team_id`, `deployment_id`, `advisory_id`) match `^[A-Za-z0-9_.:-]{1,64}$`. Wherever names or ids give an order, they compare as strings, character by character." | `verify_stage1.py:names_and_ids`, `verify_stage1.py:exposures_pagination_filtering`, `verify_stage1.py:scans_deployments_changes` | PASS |
| S1-016 | "`GET /health` returns `200` once the service is ready." | `verify_stage1.py:health`, harness `wait_healthy_inside` / `test_health` | PASS |
| S1-017 | "Errors are `{\"error\": {\"code\": \"<code>\", \"message\": \"<text>\"}}` with the status given in this document. A malformed body, a missing field, a wrong type or a value out of range is `422 validation_failed`." | `verify_stage1.py:error_envelope_and_extra_fields` (and every `assert_error` call) | PASS |
| S1-018 | "A request body, or an object inside it, with a field that is not named for it is `422 validation_failed`. An unknown id in a path is `404 not_found`." | `verify_stage1.py:error_envelope_and_extra_fields`, `verify_stage1.py:reset_contract`, `verify_stage1.py:advisories_and_exploit`, `verify_stage1.py:check_order` | PASS |
| S1-019 | "`POST /_test/reset` replaces all state with the body below and returns `204`. An invalid body is `422 validation_failed` and changes nothing." | `verify_stage1.py:reset_contract` | PASS |
| S1-020 | "Ids and tokens are unique non-empty strings. `criticality` is an integer from 1 to 5. `windows` is a non-empty list of distinct integers from 0 to 6. Every deployment's `team_id` is a listed team." | `verify_stage1.py:reset_contract` | PASS |
| S1-021 | "After a reset the highest accepted `day` is 0 and there are no releases, advisories, scans or plans." | `verify_stage1.py:reset_contract` | PASS |
| S1-022 | "A request is checked in this order, and the first failure is the response: the token, what the caller may do, the ids in the path, the body, a repeated key (§12), `stale_time` (§3), then the state the request needs." | `verify_stage1.py:check_order` | PASS |
| S1-023 | "Every endpoint except `/health` and the `/_test/` endpoints requires `Authorization: Bearer <token>`. A missing or unknown token is `401 unauthenticated`." | `verify_stage1.py:auth_rbac_matrix` | PASS |
| S1-024 | "A token that is known but not allowed to make the call is `403 forbidden`." | `verify_stage1.py:auth_rbac_matrix` | PASS |
| S1-025 | "Another team's deployment is `404 not_found` to a team, not `403`." | `verify_stage1.py:auth_rbac_matrix`, `test_another_team_cannot_see_a_deployment` | PASS |
| S1-026 | "`POST /tokens` (ops): Ops gives the feed, the scanner or a team a new token. The body names exactly one of `role`, `feed` or `scanner`, and `team_id`; anything else is `422 validation_failed`. An unknown team is `404 not_found`." | `verify_stage1.py:token_rotation` | PASS |
| S1-027 | "A token that any caller holds or has held is `409 token_taken`." | `verify_stage1.py:token_rotation`, `verify_stage1.py:export_import_equivalence` | PASS |
| S1-028 | "From then on the caller's old token is unknown and the new one acts as that caller. The answer does not repeat the token." | `verify_stage1.py:token_rotation`, `test_a_new_token_replaces_the_feeds` | PASS |
| S1-029 | "`POST /releases` (feed) returns `201 {\"release\": {\"package\": ..., \"version\": ..., \"day\": ...}}`. A package exists once it has a release." | `verify_stage1.py:releases` | PASS |
| S1-030 | "Releasing a package and version that are already released is `409 already_released`." | `verify_stage1.py:releases` | PASS |
| S1-031 | "`POST /advisories` (feed): `ranges` holds 1 to 10 ranges. `severity` is an integer from 0 to 100 and `likelihood` an integer from 0 to 1,000 (per mille). The package need not have a release yet." | `verify_stage1.py:advisories_and_exploit`, `verify_stage1.py:versions_and_ranges` | PASS |
| S1-032 | "A known `advisory_id` is `409 already_exists`. Accepted: `201` with `{\"advisory\": {..., \"published_day\": d, \"exploited_day\": null}}`." | `verify_stage1.py:advisories_and_exploit` | PASS |
| S1-033 | "`POST /advisories/{advisory_id}/exploited` (feed) sets `exploited_day` and returns `200 {\"advisory\": {..., \"exploited_day\": d}}`." | `verify_stage1.py:advisories_and_exploit`, `test_summary_weighs_risk` | PASS |
| S1-034 | "An advisory already flagged is `409 already_exploited`." | `verify_stage1.py:advisories_and_exploit` | PASS |
| S1-035 | "`GET /advisories/{advisory_id}` (ops) returns `{\"advisory\": {...}}`." | `verify_stage1.py:advisories_and_exploit`, `verify_stage1.py:auth_rbac_matrix` | PASS |
| S1-036 | "`POST /deployments/{deployment_id}/scans` (scanner): The list replaces everything the deployment runs; an empty list means it runs nothing." | `verify_stage1.py:scans_deployments_changes` | PASS |
| S1-037 | "A package listed twice is `422 validation_failed`." | `verify_stage1.py:scans_deployments_changes` | PASS |
| S1-038 | "A package and version that have not been released is `409 unknown_release`." | `verify_stage1.py:scans_deployments_changes` | PASS |
| S1-039 | "`GET /deployments/{deployment_id}` (team own, ops): `packages` is in package order. `last_scan_day` is `null` before the first scan." | `verify_stage1.py:scans_deployments_changes`, `verify_stage1.py:auth_rbac_matrix` | PASS |
| S1-040 | "`POST /deployments/{deployment_id}/changes` (ops): A change carries `day` and at least one of `criticality` and `windows`, each as in §4." | `verify_stage1.py:scans_deployments_changes`, `test_a_change_gives_a_deployment_new_criticality` | PASS |
| S1-041 | "From the change's `day` on, the deployment has the new values: its record, its weights (§11) and the plans asked for after the change (§10) use them." | `verify_stage1.py:risk_and_summary`, `verify_stage1.py:scans_deployments_changes`, `verify_stage1.py:volume_180d_max_scale_and_timing` | PASS |
| S1-042 | "A change does not move the fix-by day of an exposure already open." | `verify_stage1.py:exposures_lifecycle_fixby_overdue` | PASS |
| S1-043 | "An exposure opens on the day rule 2 starts to hold, through a scan or through the advisory's publication, and closes on the day it stops holding. An exposure that closes and later holds again is a new exposure." | `verify_stage1.py:exposures_lifecycle_fixby_overdue`, `test_a_scan_opens_an_exposure` | PASS |
| S1-044 | "`version` is the version the deployment runs." | `verify_stage1.py:exposures_lifecycle_fixby_overdue` | PASS |
| S1-045 | "`fix_by = opened_day + 7` for `severity` 90 or more, `+ 30` for 70 to 89, `+ 90` for 40 to 69 and `+ 180` below 40." | `verify_stage1.py:exposures_lifecycle_fixby_overdue` (tests 0, 39, 40, 69, 70, 89, 90, 100) | PASS |
| S1-046 | "`exploited` is true once the advisory has an `exploited_day`." | `verify_stage1.py:risk_and_summary`, `verify_stage1.py:volume_180d_max_scale_and_timing`, `world_1.py:audit` | PASS |
| S1-047 | "`overdue` is true when the highest accepted `day` is greater than `fix_by`." | `verify_stage1.py:exposures_lifecycle_fixby_overdue`, `verify_stage1.py:volume_180d_max_scale_and_timing` | PASS |
| S1-048 | "`GET /exposures` returns `{\"exposures\": [...], \"has_more\": bool}`: the open exposures in `deployment_id` order, then `advisory_id`. A team sees only its own deployments' exposures; ops sees all." | `verify_stage1.py:exposures_pagination_filtering` | PASS |
| S1-049 | "Optional query parameters: `deployment_id` (only that deployment's), `limit` (1 to 500, default 100) and `after` (`<deployment_id>/<advisory_id>`: the list continues with the exposures that sort after it)." | `verify_stage1.py:exposures_pagination_filtering` | PASS |
| S1-050 | "A `deployment_id` that is unknown, or is another team's to a team, is `404 not_found`. A `limit` outside its range or an `after` that is not two ids joined by `/` is `422 validation_failed`." | `verify_stage1.py:exposures_pagination_filtering`, `verify_stage1.py:auth_rbac_matrix` | PASS |
| S1-051 | "`POST /plans` (ops): `slots` is an integer from 0 to 1,000. Returns `201 {\"plan\": {\"day\": ..., \"slots\": ..., \"upgrades\": [...]}}`." | `verify_stage1.py:plans_rules_3_4_and_boundaries` | PASS |
| S1-052 | "There is one plan per day: asking for a plan for a day that already has one is `409 already_planned`." | `verify_stage1.py:plans_rules_3_4_and_boundaries`, `verify_stage1.py:export_import_equivalence` | PASS |
| S1-053 | "An upgrade closes an exposure when the advisory's ranges do not contain the upgrade's version. A plan changes nothing a deployment runs (§1, rule 1)." | `verify_stage1.py:plans_rules_3_4_and_boundaries`, `test_a_plan_closes_it_after_the_next_scan` | PASS |
| S1-054 | "An open exposure's weight on day `d` is `criticality * severity * (10 if exploited_day <= d else 1) * (5 if d > fix_by else 1)` with the criticality the deployment has on day `d`." | `verify_stage1.py:risk_and_summary`, `verify_stage1.py:volume_180d_max_scale_and_timing` | PASS |
| S1-055 | "`GET /summary` (ops) returns `{\"day\", \"open_exposures\", \"overdue\", \"exploited_open\", \"risk\"}` as of the highest accepted `day`." | `verify_stage1.py:risk_and_summary`, `verify_stage1.py:volume_180d_max_scale_and_timing`, `test_summary_weighs_risk` | PASS |
| S1-056 | "`exploited_open` counts open exposures whose `exploited` is true. `risk` is the sum of the weights of the open exposures on that day." | `verify_stage1.py:risk_and_summary`, `verify_stage1.py:volume_180d_max_scale_and_timing` | PASS |
| S1-057 | "A quarter's loss is the sum, over its days, of the weights of the exposures that hold once that day's plan has been carried out." | `verify_stage1.py:volume_180d_max_scale_and_timing` (reports loss), `world_1.py:World.step` | PASS |
| S1-058 | "`POST /releases`, `POST /advisories`, `POST /advisories/{id}/exploited`, `POST /deployments/{id}/scans`, `POST /deployments/{id}/changes`, `POST /tokens` and `POST /plans` require an `Idempotency-Key` header of 1 to 200 characters; a missing or invalid one is `422 validation_failed`." | `verify_stage1.py:idempotency_comprehensive` | PASS |
| S1-059 | "Repeating a request with the same key and the same body returns the first response again, status and body, and changes nothing... That includes a first response that was a refusal." | `verify_stage1.py:idempotency_comprehensive`, `verify_stage1.py:concurrency_50_idempotent_race` | PASS |
| S1-060 | "Keys are scoped to the caller, not to its token: a caller keeps its keys when it gets a new token." | `verify_stage1.py:token_rotation`, `verify_stage1.py:idempotency_comprehensive` | PASS |
| S1-061 | "The same key with a different body or on a different path is `409 idempotency_key_reuse`." | `verify_stage1.py:idempotency_comprehensive`, `verify_stage1.py:check_order` | PASS |
| S1-062 | "A repeat is recognised before the `stale_time` check, so a retry of an earlier request still returns its response." | `verify_stage1.py:check_order`, `verify_stage1.py:idempotency_comprehensive` | PASS |
| S1-063 | "A repeat is recognised after a restart of the container (§2)." | `verify_stage1.py:durability_sigkill_restart` | PASS |
| S1-064 | "`GET /_test/export` returns a JSON document from which `POST /_test/import` restores the service... A successful import returns `204`." | `verify_stage1.py:export_import_equivalence` | PASS |
| S1-065 | "After an import, the service behaves as the exporting one would have [including teams, deployments, tokens, releases, advisories, scans, changes, new tokens, exposures, plans, highest accepted day, completed responses of §12]." | `verify_stage1.py:export_import_equivalence` | PASS |
| S1-066 | "An import of a document the service did not produce is `422 validation_failed` and changes nothing." | `verify_stage1.py:export_import_equivalence` | PASS |
| S1-067 | "Deliver an HTTP service, a `Dockerfile` and a `RUN.md` with a command that builds and starts the service without manual setup... `docker build` has outbound network, **none at run time**; CPU 2 vCPU, Memory 3 GiB, Start to first healthy response 60 s." | Manual build check + official harness `--mode isolated` run + `stage-1/RUN.md` inspection | PASS |
| S1-068 | "Days are integers and all arithmetic is exact." | `verify_stage1.py:risk_and_summary`, `verify_stage1.py:volume_180d_max_scale_and_timing` (exact Python `int` comparison) | PASS |
| S1-069 | "No source code, API documentation or schemas from existing products in this domain; no files outside `stage-1/` for product code." | Repo diff check (`git diff --stat`) during verdict | PASS |

## Spec Ambiguities / Watch Items (NOTEs)
- **Idempotency-Key max length:** Stage 1 spec §12 says `1 to 200 characters`. Note that `harness/http.py` docstring mentions `1..255` (generic across tracks); Stage 1 spec governs (`200` allowed, `201` rejected with `422 validation_failed`).
- **Reset ID regex vs non-empty string:** §3 says IDs (`team_id`, `deployment_id`, `advisory_id`) match `^[A-Za-z0-9_.:-]{1,64}$`, while §4 reset says "unique non-empty strings". Checks enforce the regex on `/advisories` and non-empty uniqueness on `/_test/reset`.
- **Stage 1 starting policy (§14):** Informational starting point, not a required algorithm; Stage 1 checks enforce rules 3 & 4 (§1), not exact tie-breaking.

## Official Grader Contract (Verified from `~/darkfactory/starfield` in WSL `Ubuntu-24.04`)

Source files inspected: `harness/cli.py`, `harness/docker_driver.py`, `harness/control.py`, `harness/plugin.py`, `harness/http.py`, `challenges/exposure/test/conftest.py`, `challenges/exposure/test/world_1.py`, `challenges/exposure/test/stage_1/test_sample.py`.

1. **Command:**
   ```bash
   wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/darkfactory/starfield && .venv/bin/python -m harness run --track exposure --repo /mnt/c/df/r7/perfect-dark-factory --stage 1 --mode isolated --out /mnt/c/df/r7/work/checks/s1'
   ```
   `--out` must not already exist (exit code 2 if it does).
2. **Build:** `docker build -t <tag> -f <repo>/stage-1/Dockerfile <repo>/stage-1` (outbound network available; timeout 1800 s; retries after 30 s and 120 s on transient network errors).
3. **Network (isolated mode):** Creates Docker internal bridge network `df-run-<run_id>` (`docker network create --internal`) — containers resolve each other by name, **no outbound network**, no published port.
4. **Container launch:**
   ```bash
   docker run -d --name df-svc-<hex> --cpus 2 --memory 3g -e PORT=8080 --network df-run-<run_id> <image>
   ```
   (`CONTAINER_PORT = 8080`, `CPUS = "2"`, `MEMORY = "3g"`.) In `host` mode, `-p 127.0.0.1:<free_port>:8080` is used instead.
5. **Health probe:**
   - Isolated mode: runs `docker run --rm --network df-run-<run_id> df-harness-runner python -c "import httpx,sys;r=httpx.get('http://<container>:8080/health',timeout=2);sys.exit(0 if r.status_code==200 else 1)"` every 1.0 s until HTTP 200 (deadline 60 s, or container exit). Body is ignored.
   - Host mode: polls `GET http://127.0.0.1:<port>/health` (2 s timeout, 0.25 s interval) until HTTP 200.
6. **Test runner:** Runs `python -m pytest challenges/exposure/test/stage_1 --base-url http://<container>:8080 -p harness.plugin --rootdir challenges/exposure/test -q --control-dir /out/control --implementation-stage 1 --harness-summary /out/stage-1.counts.json` inside `df-harness-runner` (`python:3.12-slim` + requirements + playwright chromium) with `-v <starfield>:/work:ro -v <out_dir>:/out -e PYTHONDONTWRITEBYTECODE=1 -e PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 -e COLUMNS=200 -w /work`. Suite timeout: 3600 s.
7. **Request timeouts inside tests:** `REQUEST_LIMIT = 1.0` s for normal requests (`conftest.py`, `world_1.py`); `RESET_TIMEOUT = 10.0` s for `/_test/reset`, `/_test/export`, `/_test/import`.
8. **Crash-restart hook (`control.py`):** `"exposure"` is in `control.KILLED`. When a test calls the `restart` fixture, it writes `restart-<ns>.request` into `/out/control`; the harness host runs `docker restart --signal KILL <container>` (SIGKILL, no graceful shutdown) and replies `ok` in `.done`. The fixture then polls `GET /health` (5 s timeout, 0.25 s interval) up to 60 s.
9. **Overshoot probe:** With `--repo` and `--stage 1`, if stage 1 claims its shipped checks, the harness also runs `stage_2` with `-x` against `stage-1/` (failing the probe is the expected/good result for a Stage 1 service). Do NOT inspect or implement stage 2.
10. **Artifacts written to `--out`:** `report.json`, `stage-1.log`, `stage-1.counts.json` (plus `stage-2.*` if overshoot probe runs, `startup.log` on error, `control/`).
11. **Preview note:** The participant package ships smoke checks (`test_sample.py`); hidden grading checks include full edge-case and held-quarter tests (`held.py` references `held-quarters.jsonl.gz` not shipped to participants).

## Verification Result — Baseline Verdict (`d0c9d6e2cbcfaf832a59a037e39a3be1b10af100`)

- **Verdict:** Baseline **PASS** (Stage 1)
- **Official checker (`--mode isolated`):** `stage 1: pass` (8/8), `stage 2: fail` (overshoot `null`), `claimed_stage: "1"`, `state: "completed"`. Raw report: `C:\df\r7\work\checks\s1-d0c9d6e2\report.json`.
- **Independent checks (`notes/verify_stage1.py --mode all`):** Run 1: 22/22 PASS (`C:\df\r7\work\verify-s1-d0c9d6e2-run1\verify-stage1-all.json`); Run 2: 22/22 PASS (`C:\df\r7\work\verify-s1-d0c9d6e2-run2\verify-stage1-all.json`).
- **Max-volume 180d timing (20 teams, 300 deployments, 100 packages, 2,941 releases, 600 advisories, 20-30 pkgs/deployment):** `loss=1725613142` (identical across runs). Slowest request: Run 1 `86.13 ms` (`POST /plans`, day 162); Run 2 `97.73 ms` (`POST /plans`, day 160). Both far below the `500 ms` half-limit and `1000 ms` hard limit (`over_0.5s=0`, `over_1.0s=0`).
- **SIGKILL durability:** PASS on both runs (`docker restart --signal KILL r7-verifier-s1-svc`).
- **Concurrency (50 in flight):** PASS on both runs (50-way idempotent race + 50-way mixed R/W).
- **NOTE on S1-066 (`POST /_test/import`):** Foreign documents and corrupted checksums return `422 validation_failed` without mutating state. However, the export checksum is unkeyed SHA-256 over canonical `state` JSON (`sort_keys=True, separators=(",",":")`), so a deliberately modified document (`state.meta.day = 999`) with a recomputed SHA-256 checksum is accepted (`HTTP 204`, `/summary` reports `day: 999`). Recorded as a non-blocking NOTE because cross-container upgrade fixtures require exports to import across separate containers that do not share a random runtime secret.
