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

---

# Stage 2 Requirements Registry — Exposure (Ecosystems & Dashboard)

Spec source: verbatim Stage 2 specification (`C:\df\spec\stage-2.md`, pasted into Lead handoff for commit `3cabfaef2ea029e837da70ca43f6cce8660dcbd9`). All Stage 1 requirements (`S1-001`..`S1-069`) continue to apply.
Automated checks: `notes/verify_stage2.py` (API/volume/concurrency/durability/upgrade) and `notes/verify_stage2_ui.py` (Playwright Chromium desktop & phone checks, executed inside `df-harness-runner`). Stage 1 regression continues via `notes/verify_stage1.py`. Raw output goes under `C:\df\r7\work\` (outside repository).

| ID | Quoted line (Stage 2 spec) | Check covering it | Status |
|---|---|---|---|
| S2-001 | "Every package belongs to an ecosystem: `plain`, `wren`, `heron` or `crane`. A package is its ecosystem and its name together: `libz` in `wren` and `libz` in `crane` are two packages, each with its own releases and advisories. A deployment may run both." | `verify_stage2.py:ecosystems_isolation_and_ordering`, `stage_2/test_sample.py:test_a_package_is_its_ecosystem_and_its_name` | PASS |
| S2-002 | "A release, an advisory and each entry of a scan's `packages` may carry `ecosystem`. Without it, the package is in `plain`. Any other value is `422 validation_failed`." | `verify_stage2.py:ecosystems_isolation_and_ordering`, `stage_2/test_sample.py:test_an_unknown_ecosystem_is_422` | PASS |
| S2-003 | "Every record that names a package carries its ecosystem beside it" (`release`, `advisory`, `deployment.packages[]`, `exposure`, `plan.upgrades[]`, `yank`). | `verify_stage2.py:ecosystems_isolation_and_ordering`, `verify_stage2.py:yanks_lifecycle_and_errors` | PASS |
| S2-004 | "A deployment's `packages` are in order of ecosystem name, then package name, each compared as a string (§3)." | `verify_stage2.py:ecosystems_isolation_and_ordering` | PASS |
| S2-005 | "`GET /exposures` takes one more optional query parameter, `ecosystem`: only the exposures of packages in that ecosystem. Any other value is `422 validation_failed`." | `verify_stage2.py:exposures_ecosystem_filter_and_pagination` | PASS |
| S2-006 | "Wherever §1–§14 speak of a package, they mean a package in its ecosystem" (including duplicate package check in a scan, release uniqueness, advisory target, plan deduplication). | `verify_stage2.py:ecosystems_isolation_and_ordering`, `verify_stage2.py:shared_slots_and_plan_rules` | PASS |
| S2-007 | "Where a version is expected (a release, a range, a scan), text that is not a version of the package's ecosystem, or is longer than 64 characters, is `422 validation_failed`. A range's bounds are in its advisory's ecosystem." | `verify_stage2.py:version_validation_all_ecosystems` | PASS |
| S2-008 | "Two versions are the same version when neither is older than the other, even when they are written differently. Every rule that compares versions uses this order, and every rule about a released version means the same version, not the same text." | `verify_stage2.py:version_equivalence_and_spellings`, `stage_2/test_sample.py:test_one_version_written_two_ways` | PASS |
| S2-009 | "Records keep a version as the request that gave it wrote it: a release as released, ranges as published, a deployment's `packages` and an exposure's `version` as the latest scan wrote them, and an upgrade as the plan wrote it." | `verify_stage2.py:version_equivalence_and_spellings`, `verify_stage2.py:yanks_lifecycle_and_errors` | PASS |
| S2-010 | "Below, a number is a non-negative integer written in decimal with at most 9 digits and no leading zero (`0` itself is allowed)." | `verify_stage2.py:version_validation_all_ecosystems` | PASS |
| S2-011 | "`plain`: As §3: `MAJOR.MINOR.PATCH`, three numbers separated by dots, compared component by component." | `verify_stage2.py:version_ordering_all_ecosystems`, `verify_stage2.py:version_validation_all_ecosystems` | PASS |
| S2-012 | "`wren`: `MAJOR.MINOR.PATCH`, optionally followed by `-` and a pre-release, optionally followed by `+` and build metadata; pre-release and build metadata are dot-separated identifiers of `[0-9A-Za-z-]+`; digit-only pre-release identifier must be a number." | `verify_stage2.py:version_validation_all_ecosystems` | PASS |
| S2-013 | "`wren` compare: core numbers; no pre-release > pre-release; pre-release id-by-id (numeric as numbers, alphanumeric as strings, numeric > alphanumeric, shorter prefix < longer); build metadata ignored." | `verify_stage2.py:version_ordering_all_ecosystems`, `verify_stage2.py:version_equivalence_and_spellings` | PASS |
| S2-014 | "`heron`: optional epoch and `!`, release of 1–5 dot-separated numbers, at most one suffix (`a`/`b`/`rc` + number, or `.post`/`.dev` + number); missing epoch is 0." | `verify_stage2.py:version_validation_all_ecosystems` | PASS |
| S2-015 | "`heron` compare: epoch; release zero-padded component by component; suffix (`.dev` < `a` < `b` < `rc` < none < `.post`); suffix number." | `verify_stage2.py:version_ordering_all_ecosystems`, `verify_stage2.py:version_equivalence_and_spellings` | PASS |
| S2-016 | "`crane`: optional epoch and `:`, upstream starting with digit, optional `-` and revision; chars `[0-9A-Za-z.+~]`; digit runs <= 9 digits (leading zeros allowed); missing epoch is 0; missing revision is `0`." | `verify_stage2.py:version_validation_all_ecosystems` | PASS |
| S2-017 | "`crane` compare: epoch, upstream, revision; alternating non-digit/digit runs; digit runs as int (empty=0); non-digit runs char-by-char: `~` < end-of-run < letters (as strings) < `.` < `+`." | `verify_stage2.py:version_ordering_all_ecosystems`, `verify_stage2.py:version_equivalence_and_spellings` | PASS |
| S2-018 | "When both range bounds are versions, `introduced` is older than `fixed` [in the advisory's ecosystem order]." | `verify_stage2.py:version_validation_all_ecosystems` (rejects equal spellings like `heron 2.0` / `2.0.0` and `wren 1.0.0+a` / `1.0.0+b`) | PASS |
| S2-019 | "In a plan, the upgrades of one `wren`, `heron` or `crane` package to the same version take one slot together, on however many deployments. Each upgrade of a `plain` package takes a slot of its own." | `verify_stage2.py:shared_slots_and_plan_rules`, `stage_2/test_sample.py:test_upgrades_to_one_version_share_a_slot` | PASS |
| S2-020 | "Rule 3 (Stage 2): A plan's upgrades take at most `slots` slots, with at most one upgrade per deployment and package" (only in-window, non-frozen deployments, released non-yanked newer versions). | `verify_stage2.py:shared_slots_and_plan_rules`, `verify_stage2.py:freezes_and_planning`, `verify_stage2.py:volume_180d_stage2_and_timing` | PASS |
| S2-021 | "Rule 4 (Stage 2): A plan's upgrades take fewer than `slots` slots only when no further upgrade allowed by 3 would close an open exposure." | `verify_stage2.py:shared_slots_and_plan_rules`, `verify_stage2.py:volume_180d_stage2_and_timing` | PASS |
| S2-022 | "`POST /yanks` (feed): `ecosystem` optional (default `plain`), returns `200 {\"yank\": {\"ecosystem\", \"package\", \"version\", \"day\"}}` naming the release as it was released." | `verify_stage2.py:yanks_lifecycle_and_errors` | PASS |
| S2-023 | "`POST /yanks` RBAC: feed only (`401 unauthenticated` missing/unknown, `403 forbidden` team/scanner/ops)." | `verify_stage2.py:yanks_lifecycle_and_errors` | PASS |
| S2-024 | "`POST /yanks`: unreleased version is `409 unknown_release`; already yanked (even written differently) is `409 already_yanked`." | `verify_stage2.py:yanks_lifecycle_and_errors` | PASS |
| S2-025 | "`POST /yanks` takes an `Idempotency-Key` as in §12 (repeat before `stale_time`, reuse `409 idempotency_key_reuse`, scoped to caller across token rotation, survives restart & export/import)." | `verify_stage2.py:yanks_lifecycle_and_errors`, `verify_stage2.py:durability_sigkill_stage2`, `verify_stage2.py:export_import_stage2` | PASS |
| S2-026 | "From the yank on, no plan upgrades to the yanked release: rule 3 of §1 allows only released versions that are not yanked. A scan may still report a yanked release." | `verify_stage2.py:yanks_lifecycle_and_errors`, `stage_2/test_sample.py:test_a_yanked_release_is_never_planned` | PASS |
| S2-027 | "`POST /freezes` (team own deployments, ops): returns `201 {\"freeze\": {\"deployment_id\", \"from\", \"until\", \"day\"}}`." | `verify_stage2.py:freezes_and_planning`, `stage_2/test_sample.py:test_a_freeze_answers_what_it_freezes` | PASS |
| S2-028 | "`POST /freezes` validation & RBAC: `from >= day`, `until >= from`; feed/scanner `403 forbidden`; unknown deployment or another team's deployment to a team is `404 not_found`." | `verify_stage2.py:freezes_and_planning` | PASS |
| S2-029 | "`POST /freezes` takes an `Idempotency-Key` as in §12 (repeat before `stale_time`, reuse `409 idempotency_key_reuse`, scoped to caller across token rotation, survives restart & export/import)." | `verify_stage2.py:freezes_and_planning`, `verify_stage2.py:durability_sigkill_stage2`, `verify_stage2.py:export_import_stage2` | PASS |
| S2-030 | "A deployment is frozen on every day from `from` to `until` of each of its freezes. On a day it is frozen, a plan has no upgrade of it, whatever its windows." | `verify_stage2.py:freezes_and_planning`, `verify_stage2.py:volume_180d_stage2_and_timing` | PASS |
| S2-031 | "`POST /_test/import` also accepts a document exported by the stage-1 service. Every package in it is in `plain`, and the quarter continues from where the export left it." | `verify_stage2.py:upgrade_from_stage1_export` (cross-service test using `stage-1` container or `--previous-base-url`) | PASS |
| S2-032 | "A response completed before the [stage-1] export is repeated exactly as it was" (idempotency replay after stage-1 → stage-2 import, including refusal responses, token rotation, and `stale_time`). | `verify_stage2.py:upgrade_from_stage1_export` | PASS |
| S2-033 | "Stage 2 `GET /_test/export` → `POST /_test/import` preserves ecosystems, version spellings, yanks, freezes, exposures, plans, tokens, highest accepted day, and completed §12 responses." | `verify_stage2.py:export_import_stage2` | PASS |
| S2-034 | "`GET /dashboard` serves a page for the operations team and needs no token. It is served by the service itself and loads nothing from any other host." | `verify_stage2_ui.py` (HTTP 200 without auth + zero off-origin requests/resources) | PASS |
| S2-035 | "Before `dashboard-open` succeeds, no `summary-*` or `exposure-*` element is visible." | `verify_stage2_ui.py` | PASS |
| S2-036 | "Dashboard exposes `dashboard-token`, `dashboard-open`, `dashboard-refresh`, `dashboard-error` (`data-testid`)." | `verify_stage2_ui.py` | PASS |
| S2-037 | "`dashboard-error` is visible with a message when the token is not the ops token; no part of the fleet is shown with it. Absent or hidden otherwise." | `verify_stage2_ui.py` (empty, invalid, team, feed, scanner tokens; also switching from valid ops token to invalid token hides fleet) | PASS |
| S2-038 | "`summary-day`, `summary-open-exposures`, `summary-overdue`, `summary-exploited-open`, `summary-risk` show the five fields of `GET /summary`, each as a plain decimal integer." | `verify_stage2_ui.py`, `stage_2/test_sample.py:test_the_dashboard_shows_the_summary` | PASS |
| S2-039 | "`exposures-ecosystem` is a `select` with five options (`\"\"`, `plain`, `wren`, `heron`, `crane`); choosing one shows the matching exposures." | `verify_stage2_ui.py` | PASS |
| S2-040 | "`exposures` container holds the first 50 exposures of `GET /exposures` in the chosen ecosystem, in that order (even when > 50 exist)." | `verify_stage2_ui.py` | PASS |
| S2-041 | "Each exposure row exposes `exposure-{deployment_id}/{advisory_id}`, `-package` (`<ecosystem> <package>`), `-version` (as written), `-due` (`fix_by` plain decimal integer), and `-state` (`exploited` else `overdue` else `open`)." | `verify_stage2_ui.py` | PASS |
| S2-042 | "`dashboard-refresh` reads the fleet again, keeping the token and the ecosystem filter." | `verify_stage2_ui.py` | PASS |
| S2-043 | "Dashboard usability & layout: rendered desktop (`1280x720`) and phone (`390x844`) screenshots inspected for visibility, readability, contrast, horizontal overflow, states, and keyboard navigation." | `verify_stage2_ui.py` (9 screenshots under `C:\df\r7\work\ui-s2-f6617070\`; DOM/overflow/keyboard/contrast/dimensions verified; note pixel-raster viewing unavailable in ACP bridge) | PASS |
| S2-044 | "Stage 2 concurrency: up to 50 in flight including yanks, freezes, scans, advisories, plans, idempotent races." | `verify_stage2.py:concurrency_50_stage2` | PASS |
| S2-045 | "Stage 2 durability: SIGKILL restart preserves alternate-spelling releases, yanks, freezes, plans, exposures, and idempotency records." | `verify_stage2.py:durability_sigkill_stage2` | PASS |
| S2-046 | "Stage 2 max volume & latency: 20 teams, 300 deployments, 100 packages across 4 ecosystems, ~3,000 releases, 600 advisories, 20–30 pkgs/deployment, 180 days with yanks and freezes; per-request `<= 0.5 s` half-limit target / `<= 1.0 s` hard limit." | `verify_stage2.py:volume_180d_stage2_and_timing` (Run 1: 4 req > 0.5 s, slowest `529.549 ms`; Run 2: 15 req > 0.5 s, slowest `569.011 ms`; 0 > 1.0 s) | BLOCKED |
| S2-047 | "Extra-field rejection (`422 validation_failed`) on `/yanks`, `/freezes`, and ecosystem-carrying payloads; Stage 2 request check order (§4)." | `verify_stage2.py:yanks_lifecycle_and_errors`, `verify_stage2.py:freezes_and_planning`, `verify_stage2.py:check_order_stage2` | PASS |
| S2-048 | "Delivery & repo hygiene: `stage-2/` contains source files, `Dockerfile`, and `RUN.md`; `stage-1/` and stages 3–4 untouched; Stage 1 regression passes against `stage-2/`." | Official checker `--stage 2 --mode isolated` (stage 1 8/8, stage 2 12/12), `git diff stage-1-locked..f661707 -- stage-1/` empty; `verify_stage1.py --mode functional` 14/18 (4 expected diffs due to `ecosystem: "plain"`) | PASS |

## Stage 2 Grader Contract (Verified from `~/darkfactory/starfield` in WSL `Ubuntu-24.04`)

Source files inspected: `harness/cli.py`, `harness/plugin.py`, `challenges/exposure/test/conftest.py`, `challenges/exposure/test/world_2.py`, `challenges/exposure/test/stage_2/test_sample.py`.

1. **Command:**
   ```bash
   wsl -d Ubuntu-24.04 -e bash -lc 'cd ~/darkfactory/starfield && .venv/bin/python -m harness run --track exposure --repo /mnt/c/df/r7/perfect-dark-factory --stage 2 --mode isolated --out /mnt/c/df/r7/work/checks/s2'
   ```
   `--out` must not already exist (exit code 2 if it does).
2. **Cumulative suites:** `--stage 2` runs BOTH `stage_1` and `stage_2` suites against `stage-2/` with `--implementation-stage 2`.
3. **Upgrade source container (`--previous-base-url`):** Because `int(stage) >= 2`, the harness builds `<repo>/stage-1` (`stage-1/Dockerfile`), launches it with `--cpus 2 --memory 3g -e PORT=8080` on the same internal network `df-run-<run_id>`, waits for `GET /health` HTTP 200, and passes `--previous-base-url http://<source_container>:8080` to pytest. `conftest.py:upgraded` plays a Stage 1 quarter against `previous`, exports via `GET /_test/export`, imports into `stage-2` via `POST /_test/import`, and continues playing against `stage-2`.
4. **Browser / Playwright (`harness/plugin.py`):**
   - Executed inside `df-harness-runner` (which bundles `playwright` + full Chromium, `channel="chromium"`).
   - Launched with `--unsafely-treat-insecure-origin-as-secure=<scheme>://<netloc>` so container-name HTTP origins behave as secure contexts (matching loopback).
   - Fresh browser context per test (`base_url=base_url`, 30 s default timeout).
   - Elements are located **strictly** by `[data-testid='<name>']` (`tid` fixture).
   - `conftest.py:dashboard(token)` navigates to `/dashboard`, fills `dashboard-token`, clicks `dashboard-open`, and waits for `[data-testid='summary-day']:visible, [data-testid='dashboard-error']:visible`.
5. **Overshoot probe:** If Stage 2 claims its shipped checks, the harness runs `stage_3` with `-x` against `stage-2/` (passing `--previous-base-url <base_url>`). Failing the probe is expected (`overshoot: null`). Do NOT inspect or implement stage 3.
6. **Restart hook:** Same `control.KILLED` SIGKILL contract as Stage 1 (`docker restart --signal KILL <container>`).
7. **Timeouts:** `REQUEST_LIMIT = 1.0` s; `RESET_TIMEOUT = 10.0` s for `/_test/reset`, `/_test/export`, `/_test/import`.
8. **Stage 2 ambiguities / watch items:**
   - **Stage 1 regression with `ecosystem` field:** Stage 2 adds `"ecosystem": "plain"` to records naming packages. Stage 1 checks using `fx.named(...)` tolerate the extra field; Stage 1's `verify_stage1.py` strict dict-equality checks report 4 expected shape differences against `stage-2/`.
   - **`POST /yanks` with duplicate/unknown release:** Both use version equivalence in the package's ecosystem (`heron 2.0.0` matches released `heron 2.0`), and the response echoes the version **as released** (`"2.0"`).
   - **Starting policy:** Informational, not mandatory; checks enforce rules 3 & 4 (with shared slots, non-yanked, non-frozen) and exact weight/loss arithmetic.
   - **Candidate budget:** Zero on Stage 2 (`notes/decisions.md`); no strategist record required.

## Verification Result — Baseline Verdict (`f6617070312f9b63222aa96d43f17b84cd0f4ed7`)

- **Verdict:** **BLOCKED** (Stage 2 baseline)
- **Blocking requirement (`S2-046` / `S1-008`):** Stage 1 spec (`stage-1.md`, continuing to apply in Stage 2): `"Data volume: up to 20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment and 180 days; Per-request timeout: 1 s (10 s for POST /_test/reset and POST /_test/import)"`. Per verifier mandate, response time over half the stated limit (`500 ms`) on the largest stated volume is **BLOCKED**.
- **Check script fixes applied (on `stage-2-verdict` branch, `notes/verify_stage2.py` only; `stage-1/` and `stage-2/` untouched):**
  1. `check_version_ordering_all_ecosystems`: swapped `1.0.0-alpha.1` and `1.0.0-alpha.beta` (Stage 2 spec states numeric pre-release identifiers are newer than alphanumeric ones: `alpha.beta < alpha.1`).
  2. `check_volume_180d_stage2_and_timing`: changed package ecosystem formula from `(i + (i // distinct)) % 4` to `(i + 2 * (i // distinct)) % 4` with uniqueness assertion (previously `i=0` and `i=67` both produced `("plain", "lib001")`).
  3. Added diagnostic summary (`per_endpoint_max_ms`, `slowest`, `over_0.5s`, `over_1.0s`, `slow_rows`, `loss`) to volume timing failure message.
- **Official checker (`--stage 2 --mode isolated`):** `state: "completed"`, `revision: "f6617070312f9b63222aa96d43f17b84cd0f4ed7"`, `run_id: "f86dc16cfd4047728fba1d2c6aadc792"`, `stages: {"1": "pass", "2": "pass"}` (Stage 1: `8/8`, Stage 2: `12/12`), Stage 3 probe `fail` (`overshoot: null`), `claimed_stage: "2"`. Raw report: `C:\df\r7\work\checks\s2-f6617070\report.json`.
- **No-network startup smoke check:** `docker run --network none` served HTTP 200 on `/health` and `/dashboard` (`NONET_OK`).
- **Independent API suite (`notes/verify_stage2.py --mode all`, 2 runs):**
  - Run 1 (`C:\df\r7\work\verify-s2-f6617070-run1\verify-stage2-all.json`): `13 passed, 1 failed` (`volume_180d_stage2_and_timing` failed: `4` requests > `500 ms`, `0` > `1000 ms`, slowest `529.549 ms` on `POST /plans`, HTTP 201).
  - Run 2 (`C:\df\r7\work\verify-s2-f6617070-run2\verify-stage2-all.json`): `13 passed, 1 failed` (`volume_180d_stage2_and_timing` failed: `15` requests > `500 ms`, `0` > `1000 ms`, slowest `569.011 ms` on `POST /plans`, HTTP 201; `loss=162670552`, `releases=2593`, `advs=600`, `yanks=44`, `freezes=60`, `reqs=12559`).
  - Run 2 per-endpoint max ms: `POST /plans`: **569.01**, `POST /deployments/{id}/scans`: `149.24`, `POST /advisories`: `129.25`, `GET /exposures`: `127.74`, `POST /releases`: `82.51`, `POST /yanks`: `20.95`, `GET /summary`: `16.20`, `POST /advisories/{id}/exploited`: `14.10`, `POST /freezes`: `6.97`.
  - All functional invariants inside the 180-day volume simulation (slot cost, Rule 4, freeze/yank exclusion, summary risk arithmetic) passed on both runs.
- **Dashboard UI suite (`notes/verify_stage2_ui.py` inside `df-harness-runner`):** `7 passed, 0 failed`, `off_origin_requests: []`, `page_errors: []`, expected 401/403 console messages on invalid token tests only. Desktop (`1280x720`) and phone (`390x844`) zero horizontal overflow (`scrollWidth == innerWidth`), `kb_tab_direct_to_open: true`, Space refresh preserves token & ecosystem filter, all required `data-testid` states verified, WCAG AA/AAA text contrast (5.42:1–14.55:1; focus ring 3.19:1). 9 screenshots saved in `C:\df\r7\work\ui-s2-f6617070\` (dimensions verified: desktop `1280x720`/`1280x4920`, phone `390x844`/`390x10689`). *Disclosure:* pixel-raster viewing via `view_file` is unavailable in this ACP bridge (returns raw PNG bytes), so UI layout verification used DOM bounding boxes, overflow, computed styles/contrast, and PNG dimensions.
- **Stage 1 regression (`notes/verify_stage1.py --mode functional`):** `14 passed, 4 failed` (`C:\df\r7\work\verify-s1-on-s2-f6617070\verify-stage1-functional.json`). All 4 failures are strict Stage 1 dict-equality checks expecting no `"ecosystem"` field (`releases`, `advisories_and_exploit`, `scans_deployments_changes`, `plans_rules_3_4_and_boundaries`), matching Stage 2's explicit requirement.
- **Repo hygiene:** `git diff stage-1-locked..f661707 -- stage-1/` is empty; no `stage-3/` or `stage-4/` directories exist.
- **Non-blocking NOTE retained:** S1-066 unkeyed SHA-256 export checksum.
- **Cleanup:** All `r7-verifier-*` containers removed (`docker ps -a --filter name=r7-verifier` empty).

