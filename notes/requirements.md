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
| S2-043 | "Dashboard usability & layout: rendered desktop (`1280x720`) and phone (`390x844`) screenshots inspected for visibility, readability, contrast, horizontal overflow, states, and keyboard navigation." | `verify_stage2_ui.py` (9 screenshots under `C:\df\r7\work\ui-s2-f67485fa\`; DOM/overflow/keyboard/contrast/dimensions verified; pixel-raster viewing unavailable in ACP bridge) | PASS |
| S2-044 | "Stage 2 concurrency: up to 50 in flight including yanks, freezes, scans, advisories, plans, idempotent races." | `verify_stage2.py:concurrency_50_stage2` | PASS |
| S2-045 | "Stage 2 durability: SIGKILL restart preserves alternate-spelling releases, yanks, freezes, plans, exposures, and idempotency records." | `verify_stage2.py:durability_sigkill_stage2` | PASS |
| S2-046 | "Stage 2 max volume & latency: 20 teams, 300 deployments, 100 packages across 4 ecosystems, ~3,000 releases, 600 advisories, 20–30 pkgs/deployment, 180 days with yanks and freezes; per-request `<= 0.5 s` half-limit target / `<= 1.0 s` hard limit." | `verify_stage2.py:volume_180d_stage2_and_timing` on `f67485fa` (Run 1: `0` > 0.5 s, slowest `144.712 ms`; Run 2: `0` > 0.5 s, slowest `181.204 ms`; `loss=162670552`) | PASS |
| S2-047 | "Extra-field rejection (`422 validation_failed`) on `/yanks`, `/freezes`, and ecosystem-carrying payloads; Stage 2 request check order (§4)." | `verify_stage2.py:yanks_lifecycle_and_errors`, `verify_stage2.py:freezes_and_planning`, `verify_stage2.py:check_order_stage2` | PASS |
| S2-048 | "Delivery & repo hygiene: `stage-2/` contains source files, `Dockerfile`, and `RUN.md`; `stage-1/` and stages 3–4 untouched; Stage 1 regression passes against `stage-2/`." | Official checker `--stage 2 --mode isolated` on `f67485fa` (stage 1 8/8, stage 2 12/12), `git diff stage-1-locked..f67485fa -- stage-1/` empty; `verify_stage1.py --mode functional` 14/18 (4 expected diffs due to `ecosystem: "plain"`) | PASS |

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


## Verification Result — Baseline Recheck Verdict (`f67485faf1ee36042f649ab6127581a5dd2d245f`)

- **Verdict:** **PASS** (Stage 2 baseline recheck)
- **Prior BLOCKED finding (`S2-046` / `S1-008`) resolved:** On `f6617070312f9b63222aa96d43f17b84cd0f4ed7`, `POST /plans` hit `529.549 ms` / `569.011 ms` (over the `500 ms` half-limit). On `f67485faf1ee36042f649ab6127581a5dd2d245f`, all `12,559` timed requests across both 180-day max-volume runs finished well under `500 ms` (`0` > `0.5 s`, `0` > `1.0 s`).
- **Official checker (`--stage 2 --mode isolated`):** `state: "completed"`, `revision: "f67485faf1ee36042f649ab6127581a5dd2d245f"`, `run_id: "519de96b5a2c44a78cb8f1ea36ae362f"`, `stages: {"1": "pass", "2": "pass"}` (Stage 1: `8/8`, Stage 2: `12/12`), Stage 3 probe `fail` (`0/6`, `overshoot: null`), `claimed_stage: "2"`, `highest_contiguous: 2`. Raw report: `C:\df\r7\work\checks\s2-f67485fa\report.json`.
- **No-network startup smoke check:** `docker run --network none` served HTTP 200 on `/health` and `/dashboard` (`NONET_OK 200 200`).
- **Independent API suite (`notes/verify_stage2.py` at `de242071e060655f3417f0c6519e96b0f111660c`, `--mode all`, 2 runs, seed `20261222`):**
  - Run 1 (`C:\df\r7\work\verify-s2-f67485fa-run1\verify-stage2-all.json`): `14 passed, 0 failed, 0 skipped`; `loss=162670552`, `releases=2593`, `advisories=600`, `yanks=44`, `freezes=60`, `requests_timed=12559`, slowest **`144.712 ms`** (`POST /plans`, HTTP 201), `over_0.5s=0`, `over_1.0s=0`.
    - Per-endpoint max ms (Run 1): `POST /plans` `144.71`, `POST /deployments/{id}/scans` `41.48`, `POST /advisories` `26.53`, `GET /summary` `24.23`, `POST /releases` `15.17`, `GET /exposures` `15.06`, `POST /advisories/{id}/exploited` `14.00`, `POST /yanks` `5.85`, `POST /freezes` `5.57`.
  - Run 2 (`C:\df\r7\work\verify-s2-f67485fa-run2\verify-stage2-all.json`): `14 passed, 0 failed, 0 skipped`; `loss=162670552`, `releases=2593`, `advisories=600`, `yanks=44`, `freezes=60`, `requests_timed=12559`, slowest **`181.204 ms`** (`POST /plans`, HTTP 201), `over_0.5s=0`, `over_1.0s=0`.
    - Per-endpoint max ms (Run 2): `POST /plans` `181.20`, `POST /deployments/{id}/scans` `39.41`, `POST /advisories` `30.64`, `GET /summary` `26.08`, `GET /exposures` `19.06`, `POST /releases` `17.14`, `POST /advisories/{id}/exploited` `16.38`, `POST /freezes` `6.85`, `POST /yanks` `6.41`.
- **Dashboard UI suite (`notes/verify_stage2_ui.py` inside `df-harness-runner`):** `7 passed, 0 failed`, `off_origin_requests: []`, `page_errors: []`, 15 expected 401/403 console errors only, zero horizontal overflow (`1280x720` and `390x844`), `kb_tab_direct_to_open: true`, all required `data-testid` states verified, text contrast `14.55:1` / button contrast `7.76:1`. 9 screenshots saved in `C:\df\r7\work\ui-s2-f67485fa\` (dimensions verified: desktop `1280x720`/`1280x4920`, phone `390x844`/`390x10689`; pixel-raster viewing unavailable in ACP bridge). Raw report: `C:\df\r7\work\ui-s2-f67485fa\verify-stage2-ui.json`.
- **Stage 1 regression (`notes/verify_stage1.py --mode functional`):** `14 passed, 4 failed` (`C:\df\r7\work\verify-s1-on-s2-f67485fa\verify-stage1-functional.json`); all 4 diffs are strict Stage 1 dict-equality checks expecting no `"ecosystem"` field (`releases`, `advisories_and_exploit`, `scans_deployments_changes`, `plans_rules_3_4_and_boundaries`), matching Stage 2's explicit requirement.
- **Repo hygiene:** `git diff stage-1-locked..f67485fa -- stage-1/` is empty; no `stage-3/` or `stage-4/` directories. Only `stage-2/server.py`, `notes/state/builder.md`, and `notes/usage/builder.md` changed between `f6617070` and `f67485fa`.
- **Non-blocking NOTE retained:** `S1-066` unkeyed SHA-256 export checksum.
- **Cleanup:** All `r7-verifier-*` containers removed (`docker ps -a --filter name=r7-verifier` empty).

## Stage 3 Requirements Registry (Added on `stage-3-prep`)

| ID | Spec requirement (quoted / summarized from `stage-3.md` & cumulative rules) | Check | Status |
|---|---|---|---|
| S3-001 | "A release may carry `\"requires\"`: a list of up to 10 requirements, each naming another package of the same ecosystem and a range of its versions." (>10 → `422 validation_failed`). | `verify_stage3.py:release_requires_validation_and_records` | PASS |
| S3-002 | Each requirement entry has `"package"` and `"range"` (`{"introduced": ..., "fixed": ...}`); extra fields or wrong types → `422 validation_failed`. | `verify_stage3.py:release_requires_validation_and_records` | PASS |
| S3-003 | Each requirement names another package of the release's **same ecosystem** (inherits release's ecosystem; no cross-ecosystem target). | `verify_stage3.py:release_requires_validation_and_records`, `verify_stage3.py:top_level_and_via` | PASS |
| S3-004 | "Ranges are as in §3, in the ecosystem's order (\"Versions\")." (Half-open `[introduced, fixed)`, both bounds null valid per §3, `introduced < fixed`, `<= 64` chars, valid in ecosystem; else `422`). | `verify_stage3.py:release_requires_validation_and_records` | PASS |
| S3-005 | "A requirement names a package other than the release's own" (self-requirement → `422 validation_failed`). | `verify_stage3.py:release_requires_validation_and_records` | PASS |
| S3-006 | "at most once per release." (Duplicate required package in same release → `422 validation_failed`). | `verify_stage3.py:release_requires_validation_and_records` | PASS |
| S3-007 | "The package it names need not have a release yet." (Forward reference accepted). | `verify_stage3.py:release_requires_validation_and_records` | PASS |
| S3-008 | "A release without `requires` requires nothing. ... The release record always shows `requires`, `[]` when there is none." | `verify_stage3.py:release_requires_validation_and_records` | PASS |
| S3-009 | Release record keeps requirement range bounds as written (original spelling, per Stage 2 "Versions"). | `verify_stage3.py:release_requires_validation_and_records` | PASS |
| S3-010 | "A package **requires** another on a deployment when the release of the version the deployment runs lists it." (Matched by ecosystem version equivalence). | `verify_stage3.py:top_level_and_via` | PASS |
| S3-011 | "The requirement **holds** when the deployment runs the required package at a version inside the requirement's range." (Missing required package does not hold). | `verify_stage3.py:plan_rule3_compatibility` | PASS |
| S3-012 | Check order & idempotency on `POST /releases` with `requires` (malformed `requires` → `422` before conflict/state mutation; retry replays exact response including `requires`). | `verify_stage3.py:release_requires_validation_and_records` | PASS |
| S3-013 | "A package a deployment runs is **top-level** when no other package the deployment runs requires it." (Edge exists whenever running release lists target, even if range currently fails to hold). | `verify_stage3.py:top_level_and_via` | PASS |
| S3-014 | "Every exposure gains `via`: the top-level packages from which the exposure's package can be reached by following requirements between packages the deployment runs". | `verify_stage3.py:top_level_and_via` | PASS |
| S3-015 | "`via` ... including the package itself when it is top-level." | `verify_stage3.py:top_level_and_via` | PASS |
| S3-016 | "Each is named by its package name, in package order, without repeats". | `verify_stage3.py:top_level_and_via` | PASS |
| S3-017 | "the list is empty when no top-level package reaches it." (e.g., pure requirement cycle). | `verify_stage3.py:top_level_and_via` | PASS |
| S3-018 | Requirement edges and `via` stay isolated per ecosystem (`wren/api` requiring `libz` does not link to `crane/libz`). | `verify_stage3.py:top_level_and_via` | PASS |
| S3-019 | Required packages not running on the deployment are ignored in `via` graph; alternate-spelling running versions still resolve their release's `requires`. | `verify_stage3.py:top_level_and_via` | PASS |
| S3-020 | Rule 3 (3rd sentence): "After a deployment's upgrades in a plan are carried out together, every requirement of an upgraded package holds". | `verify_stage3.py:plan_rule3_compatibility` | PASS |
| S3-021 | Rule 3 (3rd sentence): "and so does every requirement on an upgraded package." | `verify_stage3.py:plan_rule3_compatibility` | PASS |
| S3-022 | "A deployment's upgrades on one day are carried out at the same time." (Mutually satisfying multi-package upgrade set allowed). | `verify_stage3.py:plan_rule3_compatibility`, `verify_stage3.py:plan_rule4_bundle_closure` | PASS |
| S3-023 | Pre-existing broken requirements between two *non-upgraded* packages do not block upgrading an unrelated package on the same deployment. | `verify_stage3.py:plan_rule3_compatibility` | PASS |
| S3-024 | Rule 4 (replaced): "A plan's upgrades take fewer than `slots` slots only when no set of upgrades of one deployment, which rule 3 allows to be added to the plan together, would close an open exposure." | `verify_stage3.py:plan_rule4_bundle_closure`, `verify_stage3.py:volume_180d_stage3_and_timing` | PASS |
| S3-025 | Spec bundle example: `libz 1.0.0`, `api 1.0.0`, `worker 1.0.0` with `libz 1.1.0`/`2.0.0`, `api 2.0.0`, `worker 2.0.0`: 3 slots closes using `{libz 1.1.0, api 2.0.0, worker 2.0.0}` (never `2.0.0`); 2 slots leaves open. | `verify_stage3.py:plan_rule4_bundle_closure` | PASS |
| S3-026 | Shared slots, yanked releases, freezes, and maintenance windows interact correctly with bundle upgrades. | `verify_stage3.py:plan_rule4_bundle_closure` | PASS |
| S3-027 | Plans do not mutate running packages; multi-hop chains (`A -> B -> C`) and cycles (`A <-> B`) close within slot budget when compatible releases exist. | `verify_stage3.py:plan_rule4_bundle_closure` | PASS |
| S3-028 | "`GET /exposures` and `GET /summary` accept an `as_of` query parameter: a day, an integer from 0 to the highest accepted `day`. Anything else is `422 validation_failed`." | `verify_stage3.py:as_of_history_and_check_order` | PASS |
| S3-029 | On `GET /exposures`, `as_of` is "checked after `limit` and `after`." | `verify_stage3.py:as_of_history_and_check_order` | PASS |
| S3-030 | "With `as_of`, the response shows the fleet as it stood at the end of that day, after every request whose `day` was at most `as_of`, and nothing later: exposures open at the end of that day, with the `version` and `via` they had then." | `verify_stage3.py:as_of_history_and_check_order` | PASS |
| S3-031 | "`exploited` is whether the advisory's `exploited_day` is at most `as_of`, and `overdue` whether `as_of` is greater than `fix_by`." | `verify_stage3.py:as_of_history_and_check_order` | PASS |
| S3-032 | "Every other query parameter of `GET /exposures` applies as without `as_of`." (deployment_id, ecosystem, limit, fter + RBAC). | `verify_stage3.py:as_of_history_and_check_order` | PASS |
| S3-033 | `GET /summary?as_of=D` validates `as_of` identically (`0..max_day`, else `422 validation_failed`) and respects RBAC. | `verify_stage3.py:as_of_history_and_check_order` | PASS |
| S3-034 | "The summary's `day` is `as_of`, and its counts and `risk` are worked out from those exposures with weights on that day (§11)." | `verify_stage3.py:as_of_history_and_check_order` | PASS |
| S3-035 | "`GET /deployments/{deployment_id}` accepts `as_of` too, with the same rule" (RBAC/404 preserved for unknown or other team's deployment). | `verify_stage3.py:as_of_history_and_check_order` | PASS |
| S3-036 | `GET /deployments/{deployment_id}?as_of=D` shows criticality and windows as of end of day `D`, latest scan `packages` up to day `D` (empty if none), and `last_scan_day` (`null` when none). | `verify_stage3.py:as_of_history_and_check_order` | PASS |
| S3-037 | `as_of` properly isolates later scans, advisories, exploit flags, deployment criticality/window changes, and day-0 pre-scan state. | `verify_stage3.py:as_of_history_and_check_order` | PASS |
| S3-038 | "`POST /_test/import` also accepts a document exported by the stage-2 service. Its releases require nothing, every package keeps its ecosystem, and the quarter continues from where the export left it. A response completed before the export is repeated exactly as it was." | `verify_stage3.py:upgrade_from_stage2_export` | PASS |
| S3-039 | "After such an import, `as_of` must also be at least the highest `day` the document records; earlier is `422 validation_failed`." | `verify_stage3.py:upgrade_from_stage2_export` | PASS |
| S3-040 | Stage 3 export/import round-trip preserves `requires`, `via`, full `as_of` history (`0..max_day`), `last_scan_day`, yanks, freezes, and idempotency keys. | `verify_stage3.py:export_import_stage3` | PASS |
| S3-041 | Stage 3 concurrency: up to 50 in-flight requests mixing releases w/ `requires`, scans, advisories, yanks, freezes, plans, and historical `as_of` reads. | `verify_stage3.py:concurrency_50_stage3` | PASS |
| S3-042 | Stage 3 durability: `SIGKILL` restart preserves `requires`, `via`, `as_of` snapshots, `last_scan_day`, yanks, freezes, plans, and idempotency keys. | `verify_stage3.py:durability_sigkill_stage3` | PASS |
| S3-043 | Stage 3 max volume & latency (20 teams, 300 deployments, 100 packages across 4 ecosystems w/ dependency graphs & bundle waves, <=3,000 releases, 600 advisories, <=30 pkgs/deployment, 180 days + periodic `as_of` reads): `<= 0.5 s` half-limit / `<= 1.0 s` hard limit per request (`10 s` reset/import). | `verify_stage3.py:volume_180d_stage3_and_timing` | PASS |
| S3-044 | Stage 3 planning policy quality (quarter loss): private verifier scorer evaluates full-size `standard`, `shared`, `staggered`, and `dense_deps` cases on separate validation set (up to 2 strategist candidates after baseline PASS, 1 h each) and held-out set run once after freeze. | Private scorer `C:\df\r7\work\scorer-s3\score_stage3.py` (stays with verifier) | PASS (Cand 1 selected; single held-out run complete) |
| S3-045 | Delivery & repo hygiene: `stage-3/` contains source files, `Dockerfile`, `RUN.md`; `stage-1/` and `stage-2/` untouched vs locked tags; no `stage-4/`; official checker `--stage 3 --mode isolated` passes stages 1/2/3 cumulatively; Stage 1/2 regressions accounted for (`ecosystem`, `requires`, `via`). | Official checker + `git diff` + `verify_stage2.py` regression | PASS |

## Stage 3 Grader Contract (Verified from `~/darkfactory/starfield` in WSL `Ubuntu-24.04`)

- **Command:** `cd ~/darkfactory/starfield && .venv/bin/python -m harness run --track exposure --repo /mnt/c/df/r7/perfect-dark-factory --stage 3 --mode isolated --out /mnt/c/df/r7/work/checks/s3-<tag>` (output directory must not exist).
- **Cumulative suites & upgrade sources:** Runs Stage 1 (`stage_1/test_sample.py`), Stage 2 (`stage_2/test_sample.py`, with `upgrade_sources["2"] = stage-1/`), and Stage 3 (`stage_3/test_sample.py`, with `upgrade_sources["3"] = stage-2/`). Probes Stage 4 if present (expected `fail` with `overshoot: null` at Stage 3).
- **Container & timeouts:** `docker build -f stage-3/Dockerfile stage-3`; runs with `-e PORT=8080 --cpus 2 --memory 3g`, internal network (no runtime internet). `GET /health` 200 within 60 s. Per-request client timeout `1.0 s` (`10 s` for `/_test/reset` and `/_test/import`). Restarts via `docker restart --signal KILL`.
- **Stage 3 world & rule semantics (`challenges/exposure/test/world_3.py`):**
  - `requires` entries are `(ecosystem_of_release + "/" + pkg, range)`; `needs(key, v)` resolves by ecosystem version equivalence (`same()`).
  - `tops(running, needs)` builds edges ONLY between packages currently in `running` (`[d for d, _ in needs(key, v) if d in running]`); top-level set is `set(running) - required`; `via` lists sorted bare package names (`top.split("/")[1]`) reachable from top-level set (`[]` for cycles).
  - `broken(deployment_id, upgrades)` applies upgrades simultaneously to `running` and checks every requirement **of** an upgraded package OR **on** an upgraded package.
  - `closing(...)` (Rule 4) checks whether ANY set of upgrades on one deployment (mending broken requirements by moving the required package into range or the requiring package to a newer release, within `slots` total slot cost) can join the existing plan and close an open exposure.
  - `world_1.deployment_at(deployment_id, day)` returns `criticality`/`windows` from latest setting with `day <= as_of`, `packages` from latest scan with `day <= as_of` (`[]` if none), and `last_scan_day` (`None` if none).
  - `world_3.PROFILES = ("standard", "shared", "staggered")` with bundle waves (`WAVE_DAYS = range(3, 70, 16)`) adding 3 `wren` packages (`library`, `api`, `worker`) and 1 advisory per wave, plus a follow-up `worker 3.1.0` release 18–25 days later.
  - `world_3.past(world, day)` checks `GET /exposures?as_of=day`, `GET /summary?as_of=day`, and `GET /deployments/{id}?as_of=day` against end-of-day snapshots.
- **Stage 3 candidate budget (`notes/decisions.md`):** Zero candidates before baseline PASS. After baseline PASS, strategist gets at most 2 candidates (up to 1 hour each), measured individually by verifier on generated full-size cases using a separate validation set; held-out set runs once after code freeze. Scorer/generator remains private under `C:\df\r7\work\scorer-s3\`.

## Verification Result — Stage 3 Baseline Verdict (`f6c2d4b668cf9f11e67512bcfb56212ccc5127df`)

- **Verdict:** **BLOCKED** (Stage 3 baseline)
- **Blocking defect (`S3-043` / `S1-008`):** Stage 1 spec §2 (continuing to apply in Stage 3) requires per-request latency `<= 1.0 s` (`<= 0.5 s` verifier half-limit gate) on max volume (20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 pkgs/deployment, 180 days). On `f6c2d4b668cf9f11e67512bcfb56212ccc5127df`, `POST /plans` blows past both the `500 ms` half-limit and the `1.0 s` hard limit early in the 180-day Stage 3 volume simulation and hits the `10 s` client timeout:
  - Day 20 (`rels=301`, `advs=64`): `POST /plans` max **`733.0 ms`** (> `500 ms` half-limit)
  - Day 40 (`rels=505`, `advs=125`): `POST /plans` max **`3,288.3 ms`** (> `3x` hard limit)
  - Day 80 (`rels=915`, `advs=246`): `POST /plans` max **`10,001.9 ms`**
  - Day 103 (`slots=8`, `rels=1147`, `advs=316`): `POST /plans` **timed out at `10,008.2 ms`** (`C:\df\r7\work\verify-s3-f6c2d4b6-diag\verify-stage3-volume.json`).
  - Prior full `--mode all` runs also timed out in `volume_180d_stage3_and_timing` on both Run 1 (`229,140.14 ms`) and Run 2 (`238,714.06 ms`): `C:\df\r7\work\verify-s3-f6c2d4b6-run1\verify-stage3-all.json`, `C:\df\r7\work\verify-s3-f6c2d4b6-run2\verify-stage3-all.json`.
  - Other endpoint max ms through day 103 (all well under `500 ms` so far, though `as_of` reads climbed steadily): `GET /summary?as_of` `136.5`, `GET /exposures?as_of` `125.0`, `GET /deployments/{id}?as_of` `70.3`, `POST /advisories` `27.8`, `POST /deployments/{id}/scans` `23.2`, `POST /releases` `20.4`, `GET /summary` `19.1`, `GET /exposures` `17.5`, `POST /freezes` `4.8`, `POST /advisories/{id}/exploited` `4.5`, `POST /yanks` `4.2`.
  - Private loss scorer (`C:\df\r7\work\scorer-s3\score_stage3.py`) **not run** yet (waits for baseline `PASS` per candidate-budget policy).
- **Check script fixes committed on `stage-3-verdict` (`notes/verify_stage3.py` only; `stage-1/`, `stage-2/`, `stage-3/` untouched):**
  1. `assert_error`: expect Stage 1 error object `{"error": {"code": ..., "message": ...}}`.
  2. `exposure_weight` and `check_as_of_history_and_check_order`: Stage 1 §11 weight `criticality * severity * (10 if exploited else 1) * (5 if overdue else 1)`.
  3. `check_top_level_and_via`: lowercase package names `cyca` / `cycb` per §3.
  4. `check_concurrency_50_stage3`: accept exact `[(201, None), (409, "already_planned"), (409, "already_planned")]` for 3 distinct same-day plan keys.
  5. `check_volume_180d_stage3_and_timing`: `(day % 7) in windows` + per-day progress & timeout diagnostics.
  6. `check_release_requires_validation_and_records`: `both bounds null` tested as valid `201` per §3.
  7. `check_as_of_history_and_check_order` & `get_all_exposures`: removed non-spec `overdue`/`exploited` query params and fixed pagination to use `has_more`.
- **Official checker (`--stage 3 --mode isolated`):** `state: "completed"`, `revision: "f6c2d4b668cf9f11e67512bcfb56212ccc5127df"`, `run_id: "ec9c9d1db15449eaa5fab2a5675cd3d6"`, `stages: {"1": "pass", "2": "pass", "3": "pass"}` (Stage 1: `8/8`, Stage 2: `12/12`, Stage 3: `6/6`), Stage 4 probe `fail` (`0/6`, `overshoot: null`), `claimed_stage: "3"`, `highest_contiguous: 3`. Raw report: `C:\df\r7\work\checks\s3-f6c2d4b6\report.json`.
- **No-network startup smoke check (`docker run --network none`):** `/health` and `/dashboard` returned HTTP 200 (`NONET_OK 200 200`).
- **Independent Stage 3 checks (all passing functional/upgrade/concurrency/durability):**
  - `functional` (`C:\df\r7\work\verify-s3-f6c2d4b6-diag\verify-stage3-functional.json`): **`6/6 PASS`** (`release_requires_validation_and_records`, `top_level_and_via`, `plan_rule3_compatibility`, `plan_rule4_bundle_closure`, `as_of_history_and_check_order`, `export_import_stage3`).
  - `upgrade_from_stage2_export`: **PASS** in both Run 1 (`69.5 ms`) and Run 2 (`61.85 ms`).
  - `concurrency_50_stage3`: **PASS** in both Run 1 (`141.13 ms`) and Run 2 (`135.57 ms`).
  - `durability_sigkill_stage3`: **PASS** in both Run 1 (`1012.93 ms`) and Run 2 (`1010.39 ms`).
- **Dashboard UI regression (`notes/verify_stage2_ui.py`):** **`7/7 PASS`** (`C:\df\r7\work\ui-s3-f6c2d4b6\verify-stage2-ui.json`, 9 screenshots; pixel-raster viewing unavailable in ACP bridge).
- **Stage 2 regression (`notes/verify_stage2.py --mode functional`):** `9/10 PASS` (`C:\df\r7\work\verify-s2-on-s3-f6c2d4b6\verify-stage2-functional.json`); 1 failure is `ecosystems_isolation_and_ordering` asserting strict Stage 2 release dict equality without `"requires": []`.
- **Repo hygiene:** `stage-1/` diff vs `stage-1-locked` empty; `stage-2/` diff vs `stage-2-locked` empty; no `stage-4/`.
- **Non-blocking NOTE retained:** `S1-066` unkeyed SHA-256 export checksum.

## Verification Result ? Stage 3 Baseline Recheck Verdict (`1fef1a69f9ac0d32415a400a283b91294e90fef3`)

- **Verdict:** **BLOCKED** (Stage 3 baseline recheck)
- **Blocking defect (`S3-043` / `S1-008`):** Although `POST /plans` improved dramatically from a `>10 s` timeout at day 103 (`f6c2d4b6`) to finishing all 180 days with `0` requests over `1.0 s` and identical baseline loss `1481679137`, it still breaches the `500 ms` verifier half-limit gate in Run 1 and sits right on the boundary in Run 2 (`notes/verify_stage3.py` from `828fcdf11a61495ede44fc559da12efcf6bb785f`, `--mode all`, fresh container `--cpus 2 --memory 3g`, seed `20261223`):
  - **Run 1 (`C:\df\r7\work\verify-s3-1fef1a69-run1\verify-stage3-all.json`):** `9/10 PASS`, **`volume_180d_stage3_and_timing` FAIL** ? slowest **`619.914 ms`** (`POST /plans`, day 161), **`over_0.5s=1`**, `over_1.0s=0`, `loss=1481679137`, `requests_timed=8689`.
  - **Run 2 (`C:\df\r7\work\verify-s3-1fef1a69-run2\verify-stage3-all.json`):** `10/10 PASS` ? slowest **`482.617 ms`** (`POST /plans`, day 177; `482.0 ms` by day 140), `over_0.5s=0`, `over_1.0s=0`, `loss=1481679137`, `requests_timed=8689`.
  - Other endpoint max ms (Run 1 / Run 2): `GET /deployments/{id}?as_of` `80.28` / `169.98`, `GET /summary?as_of` `103.82` / `100.67`, `GET /exposures?as_of` `80.51` / `69.55`, `POST /deployments/{id}/scans` `59.31` / `59.66`, `POST /advisories` `51.92` / `46.57`, `GET /summary` `45.06` / `29.50`, `POST /releases` `36.83` / `42.47`, `GET /exposures` `34.98` / `35.70`, `POST /freezes` `9.24` / `9.38`, `POST /yanks` `9.17` / `7.46`, `POST /advisories/{id}/exploited` `8.51` / `7.74`.
  - Private loss scorer (`C:\df\r7\work\scorer-s3\score_stage3.py`, `S3-044`) **NOT RUN** (waits for baseline `PASS`).
- **Official checker (`--stage 3 --mode isolated`):** `state: "completed"`, `revision: "1fef1a69f9ac0d32415a400a283b91294e90fef3"`, `run_id: "16d30982d0c849a3b5c1ac13a72dba5e"`, `stages: {"1": "pass", "2": "pass", "3": "pass"}` (Stage 1: `8/8`, Stage 2: `12/12`, Stage 3: `6/6`), Stage 4 probe `fail` (`0/6`, `overshoot: null`), `claimed_stage: "3"`, `highest_contiguous: 3`. Raw report: `C:\df\r7\work\checks\s3-1fef1a69\report.json`.
- **No-network startup smoke check (`docker run --network none`):** `/health` and `/dashboard` HTTP 200 (`NONET_OK 200 200`).
- **Other independent checks on `1fef1a69f9ac0d32415a400a283b91294e90fef3`:**
  - `functional` (`6/6`), `upgrade_from_stage2_export` (`1/1`), `concurrency_50_stage3` (`1/1`), `durability_sigkill_stage3` (`1/1`): **PASS** in both Run 1 and Run 2.
  - **Dashboard UI regression (`notes/verify_stage2_ui.py`):** **`7/7 PASS`** (`C:\df\r7\work\ui-s3-1fef1a69\verify-stage2-ui.json`, 9 screenshots, `off_origin_requests: []`, `page_errors: []`; pixel-raster viewing unavailable in ACP bridge).
  - **Stage 2 regression (`notes/verify_stage2.py --mode functional`):** `9/10 PASS` (`C:\df\r7\work\verify-s2-on-s3-1fef1a69\verify-stage2-functional.json`; 1 expected Stage 2 release dict-equality diff in `ecosystems_isolation_and_ordering` lacking `"requires": []`).
- **Repo hygiene:** `stage-1/` diff vs `stage-1-locked` empty; `stage-2/` diff vs `stage-2-locked` empty; no `stage-4/`.
- **Non-blocking NOTE retained:** `S1-066` unkeyed SHA-256 export checksum.

## Verification Result ? Stage 3 Baseline Recheck Verdict (`cc011f2e95c37fdd28eb984fec12b7ed1a8452cf`)

- **Verdict:** **BLOCKED** (Stage 3 baseline recheck)
- **Blocking defect (`S3-043` / `S1-008`):** Both cold full 180-day Stage 3 max-volume runs failed the `500 ms` verifier half-limit gate (`notes/verify_stage3.py` from `828fcdf11a61495ede44fc559da12efcf6bb785f`, `--mode all`, fresh container `--cpus 2 --memory 3g`, seed `20261223`, `SIGKILL` immediately before volume):
  - **Run 1 (`C:\df\r7\work\verify-s3-cc011f2e-run1\verify-stage3-all.json`):** `9/10 PASS`, **`volume_180d_stage3_and_timing` FAIL** ? **`over_0.5s=4`**, `over_1.0s=0`, slowest **`664.772 ms`** (`POST /plans`, day 134), `loss=1481679137`, `requests_timed=8689`. Slow rows: day 134 (`664.772 ms`), day 140 (`500.122 ms`), day 159 (`502.818 ms`), day 171 (`521.802 ms`).
  - **Run 2 (`C:\df\r7\work\verify-s3-cc011f2e-run2\verify-stage3-all.json`):** `9/10 PASS`, **`volume_180d_stage3_and_timing` FAIL** ? **`over_0.5s=4`**, `over_1.0s=0`, slowest **`602.804 ms`** (`POST /plans`, day 164), `loss=1481679137`, `requests_timed=8689`. Slow rows: day 134 (`582.215 ms`), day 140 (`514.577 ms`), day 159 (`525.094 ms`), day 164 (`602.804 ms`).
  - Other endpoint max ms (Run 1 / Run 2): `GET /exposures?as_of` `182.31` / `106.77`, `GET /summary?as_of` `66.79` / `149.03`, `POST /deployments/{id}/scans` `71.22` / `104.00`, `GET /deployments/{id}?as_of` `68.77` / `75.08`, `POST /advisories` `47.38` / `70.74`, `GET /exposures` `34.54` / `48.74`, `GET /summary` `29.80` / `47.01`, `POST /releases` `22.63` / `34.52`, `POST /freezes` `7.47` / `9.26`, `POST /advisories/{id}/exploited` `7.20` / `8.78`, `POST /yanks` `6.97` / `7.78`.
  - **Measurement note:** `r7-builder-s3-margin` was concurrently active on the same Docker host during this timing run (~`36.96%` CPU snapshot during Run 2). Even so, the builder's own solo cold run peaked at `486.09 ms` (only `13.91 ms` below `500 ms`), leaving insufficient headroom against host jitter/cold PyPy startup.
  - **Hot-path pointers (`stage-3/server.py`):** `groups_key = frozenset(slot_groups)` (`L505`) invalidates `attempts` (`L515`) and `search_cache` (`L473`) across all deployments whenever any unrelated slot is added; `search()` branches over every newer release without filtering to releases that resolve the broken requirement; `read_at()` (`L552-558`) scans all of `S['history']` calling `json.loads(key)` on every `as_of` read (`GET /exposures?as_of` reached `182.31 ms` here and `213.34 ms` in builder's `cold2`).
  - Private loss scorer (`C:\df\r7\work\scorer-s3\score_stage3.py`, `S3-044`) **NOT RUN** (waits for baseline `PASS`).
- **Official checker (`--stage 3 --mode isolated`):** `state: "completed"`, `revision: "cc011f2e95c37fdd28eb984fec12b7ed1a8452cf"`, `run_id: "239c7a0a92874d35afd978798b6fc05f"`, `stages: {"1": "pass", "2": "pass", "3": "pass"}` (Stage 1: `8/8`, Stage 2: `12/12`, Stage 3: `6/6`), Stage 4 probe `fail` (`0/6`, `overshoot: null`), `claimed_stage: "3"`, `highest_contiguous: 3`. Raw report: `C:\df\r7\work\checks\s3-cc011f2e\report.json`.
- **No-network startup smoke check (`docker run --network none`):** `/health` and `/dashboard` HTTP 200 (`NONET_OK 200 200`).
- **Other independent checks on `cc011f2e95c37fdd28eb984fec12b7ed1a8452cf`:**
  - `functional` (`6/6`), `upgrade_from_stage2_export` (`1/1`), `concurrency_50_stage3` (`1/1`), `durability_sigkill_stage3` (`1/1`): **PASS** in both Run 1 and Run 2.
  - **Dashboard UI regression (`notes/verify_stage2_ui.py`):** **`7/7 PASS`** (`C:\df\r7\work\ui-s3-cc011f2e\verify-stage2-ui.json`, 9 screenshots, `off_origin_requests: []`, `page_errors: []`; pixel-raster viewing unavailable in ACP bridge).
  - **Stage 2 regression (`notes/verify_stage2.py --mode functional`):** `9/10 PASS` (`C:\df\r7\work\verify-s2-on-s3-cc011f2e\verify-stage2-functional.json`; 1 expected Stage 2 dict-equality diff in `ecosystems_isolation_and_ordering` lacking `"requires": []`).
- **Repo hygiene:** `stage-1/` diff vs `stage-1-locked` empty; `stage-2/` diff vs `stage-2-locked` empty; no `stage-4/`.
- **Non-blocking NOTE retained:** `S1-066` unkeyed SHA-256 export checksum.

## Verification Result — Stage 3 Baseline Recheck Verdict (`68c8c8c117aa44aa43e7aa5be5c0b0e27d2a8f24`)

- **Verdict:** **BLOCKED** (Stage 3 baseline recheck)
- **Blocking defect (`S3-043` / `S1-008`):** On a fresh clean detached clone (`C:\df\r7\work\clean-s3-68c8c8c1`), Run 1 started on an idle Docker host (`docker ps` empty) and failed the `500 ms` half-limit gate; Run 2 passed while `r7-builder-s3-fast` had started concurrently during Run 1 (`notes/verify_stage3.py` from `828fcdf11a61495ede44fc559da12efcf6bb785f`, `--mode all`, fresh container `--cpus 2 --memory 3g`, seed `20261223`, `SIGKILL` immediately before volume):
  - **Run 1 (`C:\df\r7\work\verify-s3-68c8c8c1-run1\verify-stage3-all.json`):** `9/10 PASS`, **`volume_180d_stage3_and_timing` FAIL** — **`over_0.5s=1`**, `over_1.0s=0`, slowest **`601.437 ms`** (`POST /plans`, day 165), `loss=1481679137`, `requests_timed=8689`.
  - **Run 2 (`C:\df\r7\work\verify-s3-68c8c8c1-run2\verify-stage3-all.json`):** `10/10 PASS`, `volume_180d_stage3_and_timing` PASS — `over_0.5s=0`, `over_1.0s=0`, slowest **`449.783 ms`** (`POST /plans`, day 173), `loss=1481679137`, `requests_timed=8689`.
  - **Per-endpoint max ms (Run 1 / Run 2):** `POST /plans` `601.44` / `449.78`, `GET /exposures?as_of` `145.67` / `96.59`, `GET /deployments/{id}?as_of` `73.61` / `104.76`, `GET /summary?as_of` `79.25` / `101.38`, `POST /deployments/{id}/scans` `90.11` / `95.13`, `POST /advisories` `68.43` / `58.02`, `GET /summary` `35.03` / `63.95`, `GET /exposures` `41.13` / `39.38`, `POST /releases` `34.37` / `28.35`, `POST /yanks` `7.47` / `40.31`, `POST /advisories/{id}/exploited` `7.62` / `9.27`, `POST /freezes` `7.66` / `7.48`.
  - **Measurement note:** `docker ps` was empty before the official checker, builds, and Run 1. During Run 1, `r7-builder-s3-fast` started (~1 min before Run 2 check). Together with builder's own solo `529.503 ms` / `328.974 ms` report, `68c8c8c1` still breaches `500 ms` and lacks repeatable headroom.
  - Private loss scorer (`C:\df\r7\work\scorer-s3\score_stage3.py`, `S3-044`) **NOT RUN** (waits for baseline `PASS`).
- **Official checker (`--stage 3 --mode isolated`):** `state: "completed"`, `revision: "68c8c8c117aa44aa43e7aa5be5c0b0e27d2a8f24"`, `run_id: "e7c0bd238f3f42e395bd43a9835e049a"`, Stage 1 `8/8`, Stage 2 `12/12`, Stage 3 `6/6`, Stage 4 probe `fail` (`0/6`, `overshoot: null`), `claimed_stage: "3"`, `highest_contiguous: 3`. Raw report: `C:\df\r7\work\checks\s3-68c8c8c1\report.json`.
- **No-network smoke (`--network none`):** `/health` HTTP `200`, `/dashboard` HTTP `200` (`NONET_OK 200 200`).
- **Other independent checks on `68c8c8c117aa44aa43e7aa5be5c0b0e27d2a8f24`:**
  - `notes/verify_stage3.py` functional (`6/6`), `upgrade_from_stage2_export`, `concurrency_50_stage3`, and `durability_sigkill_stage3` **PASS** in both Run 1 and Run 2.
  - **Dashboard UI regression (`notes/verify_stage2_ui.py`):** **`7/7 PASS`** (`C:\df\r7\work\ui-s3-68c8c8c1\verify-stage2-ui.json`, 9 screenshots, `off_origin_requests: []`, `page_errors: []`; pixel-raster viewing unavailable in ACP bridge).
  - **Stage 2 regression (`notes/verify_stage2.py --mode functional`):** `9/10 PASS` (`C:\df\r7\work\verify-s2-on-s3-68c8c8c1\verify-stage2-functional.json`; 1 expected Stage 2 dict-equality diff in `ecosystems_isolation_and_ordering` at line 339 lacking `"requires": []`).
- **Repo hygiene:** `stage-1/` vs `stage-1-locked` empty; `stage-2/` vs `stage-2-locked` empty; no `stage-4/`. Non-blocking `S1-066` note retained.


## Verification Result — Stage 3 Baseline Recheck Verdict (`4e56dde8a4c9f88e2adffc9013611785f5fdc983`)

- **Verdict:** **BLOCKED** (Stage 3 baseline recheck)
- **Blocking defect (`S3-043` / `S1-008`):** On a fresh clean detached clone (`C:\df\r7\work\clean-s3-4e56dde8`), both cold full 180-day Stage 3 max-volume runs failed the `500 ms` verifier half-limit gate (`C:\df\r7\work\verify_stage3_corrected.py`, byte-equivalent to `notes/verify_stage3.py` from `828fcdf`, `--mode all`, fresh container `--cpus 2 --memory 3g`, seed `20261223`, `SIGKILL` immediately before volume):
  - **Run 1 (`C:\df\r7\work\verify-s3-4e56dde8-run1\verify-stage3-all.json`):** `9/10 PASS`, **`volume_180d_stage3_and_timing` FAIL** — **`over_0.5s=1`**, `over_1.0s=0`, slowest **`525.149 ms`** (`POST /plans`, day 177), `loss=1481679137`, `requests_timed=8689`, total volume ms `176044.27`.
  - **Run 2 (`C:\df\r7\work\verify-s3-4e56dde8-run2\verify-stage3-all.json`):** `9/10 PASS`, **`volume_180d_stage3_and_timing` FAIL** — **`over_0.5s=1`**, `over_1.0s=0`, slowest **`631.741 ms`** (`POST /plans`, day 160), `loss=1481679137`, `requests_timed=8689`, total volume ms `179217.27`.
  - **Per-endpoint max ms (Run 1 / Run 2):** `POST /plans` `525.15` / `631.74`, `GET /summary?as_of` `39.24` / `214.88`, `POST /releases` `42.55` / `147.76`, `POST /deployments/{id}/scans` `74.86` / `144.48`, `POST /advisories` `61.32` / `90.61`, `GET /deployments/{id}?as_of` `36.53` / `83.58`, `GET /exposures` `51.42` / `82.58`, `GET /exposures?as_of` `49.58` / `78.10`, `GET /summary` `50.41` / `63.24`, `POST /advisories/{id}/exploited` `29.73` / `56.90`, `POST /yanks` `30.03` / `30.87`, `POST /freezes` `30.82` / `30.25`.
  - **Measurement & host-load note:** `docker ps` was empty before checker, builds, Run 1, and Run 2. However, the host was **not idle**: an external Windows `python` process consumed `~822.5%` CPU (~8.2 of 16 logical cores; `vmmemwsl` ~3%; total host CPU `~63-81%`). Total volume time increased from `127-132 s` (`68c8c8c1`) to `176-179 s` here (matching Reserve's `171-177 s`), and endpoints untouched by `HISTORY_INDEX` (`POST /freezes`, `POST /yanks`) rose from `~7.5 ms` to `~30 ms`. Note also that across Reserve's own 8 runs (`reserve-s3-1..8`), 5/8 breached `500 ms` (`511.85`–`658.11 ms`, including one `631.56 ms` scan) and `reserve-s3-3` hit `492.32 ms`, leaving only `reserve-s3-1` (`374.28 ms`) and `reserve-s3-5` (`384.68 ms`) comfortably below `500 ms`.
  - **Confirmed wins:** `HISTORY_INDEX` cut `GET /exposures?as_of` in Run 1 to `49.58 ms` (vs `145.67 ms` on `68c8c8c1`), and `GET /deployments/{id}?as_of` / `GET /summary?as_of` to `36.53` / `39.24 ms`. Cross-plan caching preserved exact loss `1481679137` and passed all functional/concurrency/durability checks.
  - Private loss scorer (`C:\df\r7\work\scorer-s3\score_stage3.py`, `S3-044`) **NOT RUN** (waits for baseline `PASS`).
- **Official checker (`--stage 3 --mode isolated`):** `state: "completed"`, `revision: "4e56dde8a4c9f88e2adffc9013611785f5fdc983"`, `run_id: "3f296712e5e1452b82ffff085a2505c7"`, Stage 1 `8/8`, Stage 2 `12/12`, Stage 3 `6/6`, Stage 4 probe `fail` (`0/6`, `overshoot: null`), `claimed_stage: "3"`, `highest_contiguous: 3`. Raw report: `C:\df\r7\work\checks\s3-4e56dde8\report.json`.
- **No-network smoke (`--network none`):** `/health` HTTP `200`, `/dashboard` HTTP `200` (`NONET_OK 200 200`).
- **Other independent checks on `4e56dde8a4c9f88e2adffc9013611785f5fdc983`:**
  - `verify_stage3_corrected.py` `functional` (`6/6`), `upgrade_from_stage2_export`, `concurrency_50_stage3`, and `durability_sigkill_stage3`: **PASS** in both Run 1 and Run 2.
  - **Dashboard UI regression (`verify_stage2_ui_828fcdf.py`):** **`7/7 PASS`** (`C:\df\r7\work\ui-s3-4e56dde8\verify-stage2-ui.json`, 9 screenshots, `off_origin_requests: []`, `page_errors: []`; pixel-raster viewing unavailable in ACP bridge).
  - **Stage 2 regression (`verify_stage2_de24207.py --mode functional`):** `9/10 PASS` (`C:\df\r7\work\verify-s2-on-s3-4e56dde8\verify-stage2-functional.json`; 1 expected Stage 2 dict-equality diff in `ecosystems_isolation_and_ordering` at line 339 lacking `"requires": []`).
- **Repo hygiene:** `stage-1/` vs `stage-1-locked` empty; `stage-2/` vs `stage-2-locked` empty; no `stage-4/`. Non-blocking `S1-066` note retained.

## Verification Result — Stage 3 Baseline Recheck Verdict (`40c7f4343641976620e269ca87717a68110c47f8`)

- **Verdict:** **PASS** (Stage 3 baseline recheck)
- **Verified revision:** `40c7f4343641976620e269ca87717a68110c47f8` (branch `stage-3-impl`, Reserve optimization commit on top of `4e56dde8a4c9f88e2adffc9013611785f5fdc983`; changed `stage-3/server.py`, `notes/state/reserve.md`, `notes/usage/reserve.md`; `stage-1/` and `stage-2/` untouched vs locked tags; no `stage-4/`).
- **Host condition:** Idle Docker host (`docker ps -a` empty throughout; Windows host CPU ~22-28% at start; no heavy competing Python process).
- **Diff audit (`4e56dde8..40c7f434` on `stage-3/server.py`):** Clean.
  - `put()` stores values by reference (no `copy.deepcopy`); audited all callers (`exploited`, `scans`, `changes`) replace stored dicts/lists with fresh objects rather than mutating in place, and `HISTORY_INDEX` shares those immutable references.
  - `RELEASES_SNAPSHOT` updated incrementally via `bisect_right` (release insert) and `bisect_left` (yank delete); cleared by `replace()` before bulk load.
  - `GLOBAL_FAILURES` budget-normalized failure memo is sound: `try_exposure`/`search` has no global node cap, `max_added=30` is fixed, `relevant` covers every shared slot group touching `original`, and `dep_fingerprints` + `target_generation` cover release generations for all packages in `original` and target, so a failure proven at `proven >= remaining` explores a strict superset of the search tree at `remaining`.
  - Incremental `relevant_id` int canonicalization is bijective per `(did, relevant)` within a plan.
- **Official checker (`--stage 3 --mode isolated`):** `state: "completed"`, `revision: "40c7f4343641976620e269ca87717a68110c47f8"`, `run_id: "65f1de401f6140a7806c41f576cc0c3d"`, Stage 1 `8/8`, Stage 2 `12/12`, Stage 3 `6/6`, Stage 4 probe `fail` (`0/6`, `overshoot: null`), `claimed_stage: "3"`, `highest_contiguous: 3`. Raw report: `C:\df\r7\work\checks\s3-40c7f434\report.json`.
- **No-network smoke (`--network none`):** `/health` HTTP `200`, `/dashboard` HTTP `200` (`NONET_OK 200 200`).
- **Independent full suite (`C:\df\r7\work\verify_stage3_corrected.py`, byte-equivalent to `828fcdf:notes/verify_stage3.py` after UTF-8 BOM/CRLF normalization, `--mode all`, fresh container `--cpus 2 --memory 3g`, seed `20261223`, `SIGKILL` before volume):**
  - **Run 1 (`C:\df\r7\work\verify-s3-40c7f434-run1\verify-stage3-all.json`):** **`10/10 PASS`**, `volume_180d_stage3_and_timing` **PASS** — **`over_0.5s=0`**, **`over_1.0s=0`**, slowest **`254.342 ms`** (`POST /plans`, day 131), `loss=1481679137`, `requests_timed=8689`, total volume ms `123798.59`.
    - Per-endpoint max ms: `POST /plans` `254.34`, `POST /deployments/{id}/scans` `81.70`, `GET /deployments/{id}?as_of` `51.64`, `POST /advisories` `49.94`, `GET /summary?as_of` `42.19`, `GET /summary` `39.58`, `GET /exposures` `37.90`, `GET /exposures?as_of` `34.48`, `POST /releases` `30.74`, `POST /yanks` `28.94`, `POST /freezes` `28.66`, `POST /advisories/{id}/exploited` `25.42`.
  - **Run 2 (`C:\df\r7\work\verify-s3-40c7f434-run2\verify-stage3-all.json`):** **`10/10 PASS`**, `volume_180d_stage3_and_timing` **PASS** — **`over_0.5s=0`**, **`over_1.0s=0`**, slowest **`237.09 ms`** (`POST /plans`, day 159), `loss=1481679137`, `requests_timed=8689`, total volume ms `123512.45`.
    - Per-endpoint max ms: `POST /plans` `237.09`, `POST /advisories` `49.72`, `POST /deployments/{id}/scans` `47.14`, `GET /exposures` `44.99`, `GET /exposures?as_of` `44.38`, `GET /summary` `39.41`, `POST /releases` `35.73`, `POST /freezes` `29.63`, `GET /summary?as_of` `29.39`, `GET /deployments/{id}?as_of` `28.98`, `POST /advisories/{id}/exploited` `28.16`, `POST /yanks` `27.56`.
- **Dashboard UI regression (`verify_stage2_ui_828fcdf.py` via `df-harness-runner`):** **`7/7 PASS`** (`C:\df\r7\work\ui-s3-40c7f434\verify-stage2-ui.json`, 9 screenshots, `off_origin_requests: []`, `page_errors: []`; pixel-raster viewing unavailable in ACP bridge).
- **Stage 2 regression (`verify_stage2_de24207.py --mode functional`):** `9/10 PASS` (`C:\df\r7\work\verify-s2-on-s3-40c7f434\verify-stage2-functional.json`; sole expected Stage 2 dict-equality diff in `ecosystems_isolation_and_ordering` at line 339 lacking `"requires": []`).
- **Private Stage 3 loss scorer — baseline `validation` set (full-size 180-day profiles; held-out set not run / unrevealed; `C:\df\r7\work\scorer-s3-40c7f434\validation.json`):**
  - `standard`: `loss=1996199150`, `requests_timed=6766`, slowest `169.662 ms` (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`
  - `shared`: `loss=1627028676`, `requests_timed=7129`, slowest `162.378 ms` (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`
  - `staggered`: `loss=2399786424`, `requests_timed=7233`, slowest `137.762 ms` (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`
  - `dense_deps`: `loss=2783258542`, `requests_timed=7289`, slowest `302.144 ms` (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`
  - **Aggregate validation total loss:** **`8806272792`** | **Max request across all 4 profiles:** **`302.144 ms`** (`over_0.5s_total=0`, `over_1.0s_total=0`).
- **Non-blocking NOTE retained:** `S1-066` unkeyed SHA-256 export checksum.

## Verification Result — Stage 3 FINAL Verdict (`4e5bcf77a868a14d28b7da73e94c513b881334d7`)

- **Verdict:** **PASS** (Stage 3 FINAL — code frozen; Candidate 1 integrated, Candidate 2 rejected for `500 ms` gate)
- **Checked product revision:** `4e5bcf77a868a14d28b7da73e94c513b881334d7` (branch `stage-3-integrated`; contains Candidate 1 strategist tip `9cffa722b786fd470d4011988510beafabf9a5c2`, `stage-3/server.py` byte-identical to `d328f265` / `ceaff9d4`).
- **Stage diffs & repo hygiene:**
  - `git diff --stat 9cffa722b786fd470d4011988510beafabf9a5c2 4e5bcf77a868a14d28b7da73e94c513b881334d7 -- stage-1 stage-2 stage-3 stage-4`: **empty**.
  - `git diff --stat ceaff9d4313320f71b7d07d3474e5b7ee468149e 4e5bcf77a868a14d28b7da73e94c513b881334d7 -- stage-1 stage-2 stage-3 stage-4`: **empty**.
  - `stage-1/` vs `stage-1-locked`: **empty**.
  - `stage-2/` vs `stage-2-locked`: **empty**.
  - Top-level: no `stage-4/`.
- **Official checker (`--track exposure --repo /mnt/c/df/r7/work/clean-s3-final-4e5bcf77 --stage 3 --mode isolated --out /mnt/c/df/r7/work/checks/s3-final-4e5bcf77`):** `state: "completed"`, `revision: "4e5bcf77a868a14d28b7da73e94c513b881334d7"`, `run_id: "41684cb537f9487f8258f2ea67b3ee49"`, Stage 1 `8/8`, Stage 2 `12/12`, Stage 3 `6/6`, Stage 4 probe `fail` (`0/6`, `overshoot: null`), `claimed_stage: "3"`, `highest_contiguous: 3`.
- **No-network smoke (`--network none`):** `/health` HTTP `200`, `/dashboard` HTTP `200` (`NONET_OK 200 200`).
- **Prior Candidate 1 suite on byte-identical `stage-3/` (`ceaff9d4`, `C:\df\r7\work\verify-s3-cand1-ceaff9d4\verify-stage3-all.json`, fresh `--cpus 2 --memory 3g`, `SIGKILL` before volume):** **`10/10 PASS`**, `loss=1472772836` (`-8906301` vs baseline `1481679137`), `requests_timed=8839`, slowest `213.969 ms` (`POST /plans`, day 136), `over_0.5s=0`, `over_1.0s=0`, total volume ms `127483.87`.
- **Prior Candidate 1 `validation` scorer (paired vs baseline `40c7f434` `TOTAL_LOSS=8806272792`; `C:\df\r7\work\scorer-s3-cand1-ceaff9d4\validation.json`):** `standard=1931900504` (`-3.22%`, `175.521 ms`), `shared=1593688244` (`-2.05%`, `96.202 ms`), `staggered=2354699170` (`-1.88%`, `186.385 ms`), `dense_deps=2771954852` (`-0.41%`, `354.172 ms`). `TOTAL_LOSS=8652242770` (`-154030022 ± 44350457 SE`, `-1.75%`), mean delta `-38507506 ± 11087614 SE` (`|mean|/SE=3.47`, >2 SE), leave-best-out (`standard` dropped) `-29910459 ± 9902118 SE` (`|mean|/SE=3.02`), `over_0.5s_total=0`, `over_1.0s_total=0`.
- **Rejected Candidate 2 summary (`14e5577d`, not integrated):** `validation` `TOTAL_LOSS=7387362597` (`-16.11%`, `4/4` profiles), but breached the `500 ms` half-limit gate on `dense_deps` (`586.044 ms`, `over_0.5s=2`, `over_1.0s=0`) and left only `23 ms` headroom on volume (`476.958 ms`).
- **Single `held_out` scorer run (post-freeze, once only, fresh `--cpus 2 --memory 3g`, aggregate only; `C:\df\r7\work\scorer-s3-final-4e5bcf77\held_out.json`):**
  - `standard`: `loss=1199555300`, `requests_timed=8829`, slowest `132.134 ms` (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`
  - `shared`: `loss=1551492794`, `requests_timed=9512`, slowest `129.074 ms` (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`
  - `staggered`: `loss=1553039956`, `requests_timed=8719`, slowest `182.492 ms` (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`
  - `dense_deps`: `loss=2924204944`, `requests_timed=7185`, slowest `229.833 ms` (`POST /plans`), `over_0.5s=0`, `over_1.0s=0`
  - **Aggregate `TOTAL_LOSS`:** **`7228292994`** | **Overall max:** **`229.833 ms`** (`over_0.5s_total=0`, `over_1.0s_total=0`).
- **Dashboard UI regression (`verify_stage2_ui_828fcdf.py` via `df-harness-runner`):** **`7/7 PASS`** (`C:\df\r7\work\ui-s3-final-4e5bcf77\verify-stage2-ui.json`, 9 screenshots, `off_origin_requests: []`, `page_errors: []`; pixel-raster viewing unavailable in ACP bridge).
- **Stage 2 regression (`verify_stage2_de24207.py --mode functional`):** `9/10 PASS` (`C:\df\r7\work\verify-s2-on-s3-final-4e5bcf77\verify-stage2-functional.json`; sole expected Stage 2 dict-equality diff at line 339 lacking `"requires": []`).
- **Non-blocking NOTE retained:** `S1-066` unkeyed SHA-256 export checksum.
- **Cleanup:** Zero `r7-verifier-*` containers or images remain.

## Stage 4 Requirements Registry (Added on `stage-4-prep`)

Requirements from `C:\df\spec\stage-4.md` (cumulative with Stage 1–3; `S1-xxx`..`S3-xxx` continue to apply unless restated here). All statuses are `PENDING` until Stage 4 implementation exists and is verified.

| ID | Requirement / Acceptance Criterion | Check Reference | Status |
|---|---|---|---|
| S4-001 | `POST /advisories/{advisory_id}/amendments` (feed role only; `403 forbidden` otherwise; `404 not_found` for unknown advisory). | `verify_stage4.py:check_amendments_and_withdrawals` | PENDING |
| S4-002 | Amendment body carries `day` and at least one of `ranges` and `severity` (each validated as in §7); empty/invalid body or extra invalid fields returns `422 validation_failed`. | `verify_stage4.py:check_amendments_and_withdrawals` | PENDING |
| S4-003 | Amendment takes `Idempotency-Key` as in §12 (missing -> `422 validation_failed`; exact replay returns same `200` response; different body reuse -> `409 idempotency_key_reuse`). | `verify_stage4.py:check_amendments_and_withdrawals` | PENDING |
| S4-004 | Amendment returns `200 {"advisory": {...}}` with updated `ranges`/`severity`, `amended_day` equal to amendment's `day`, and `withdrawn_day` (`null` if not withdrawn). | `verify_stage4.py:check_amendments_and_withdrawals` | PENDING |
| S4-005 | Advisory record always carries `amended_day` (day of last amendment, or `null`) and `withdrawn_day` (day of withdrawal, or `null`) on all endpoints returning advisories (including unamended Stage 1–3 advisories). | `verify_stage4.py:check_amendments_and_withdrawals` | PENDING |
| S4-006 | From the amendment's moment onward, the advisory uses the new `ranges` and/or `severity` (opening new exposures or closing existing ones as applicable). | `verify_stage4.py:check_amendments_and_withdrawals` | PENDING |
| S4-007 | `POST /advisories/{advisory_id}/withdrawal` (feed role only; `404 not_found` for unknown advisory) carries `day` only (extra fields -> `422 validation_failed`), takes `Idempotency-Key` as in §12, returns `200 {"advisory": {...}}` with `withdrawn_day: day` and preserves `amended_day`. | `verify_stage4.py:check_amendments_and_withdrawals` | PENDING |
| S4-008 | From the withdrawal's moment onward, the advisory exposes nothing (closes open exposures; historical `as_of` before withdrawal still shows them). | `verify_stage4.py:check_amendments_and_withdrawals` | PENDING |
| S4-009 | Amending, withdrawing, or flagging (`POST /advisories/{id}/exploited`) an already-withdrawn advisory returns `409 withdrawn`. | `verify_stage4.py:check_amendments_and_withdrawals` | PENDING |
| S4-010 | `POST /advisories/{advisory_id}/exploited` accepts optional `since`: an integer from `0` to the flag's `day` (non-int, bool, string, `< 0`, or `> day` -> `422 validation_failed`). | `verify_stage4.py:check_late_exploited_since` | PENDING |
| S4-011 | A `since` earlier than the advisory's `published_day` returns `409 before_publication`. | `verify_stage4.py:check_late_exploited_since` | PENDING |
| S4-012 | With `since`, `advisory.exploited_day` becomes `since`; without `since`, it becomes the flag's `day` as in §7. | `verify_stage4.py:check_late_exploited_since` | PENDING |
| S4-013 | `exploited` flag on exposures and §11 `10x` weight multiplier use `exploited_day <= day_read`, retroactively reflecting a late `since` on `as_of` reads in the present knowledge view. | `verify_stage4.py:check_late_exploited_since` | PENDING |
| S4-014 | Moment ordering: requests are ordered by `day`, and requests with the same `day` by the order the service accepted them (`(day, acceptance_seq)`). | `verify_stage4.py:check_exposures_over_time_and_fix_by` | PENDING |
| S4-015 | A deployment runs, at a moment, what its last scan up to that moment reported. | `verify_stage4.py:check_late_scans_and_last_scan_day` | PENDING |
| S4-016 | An advisory has, at a moment, the `ranges` and `severity` of its last amendment up to that moment (or those published with), and covers nothing before publication or after withdrawal. | `verify_stage4.py:check_amendments_and_withdrawals` | PENDING |
| S4-017 | An exposure runs from the moment rule 2 starts to hold until the moment it stops; its `opened_day` is the day of its first moment. Same-day close and reopen creates a new exposure with `opened_day == day`. | `verify_stage4.py:check_exposures_over_time_and_fix_by` | PENDING |
| S4-018 | Rule 5 restated: an exposure's `fix_by` is `opened_day` + days from §9 (`7` for `>=90`, `30` for `>=70`, `90` for `>=40`, `180` for `<40`) using the advisory's `severity` on the day read (highest accepted `day`, or `as_of`). | `verify_stage4.py:check_exposures_over_time_and_fix_by` | PENDING |
| S4-019 | `overdue` and §11 weight (`5x` overdue multiplier and `severity` factor) use the advisory's `severity` and resulting `fix_by` on the day read (`as_of` or highest accepted `day`). | `verify_stage4.py:check_exposures_over_time_and_fix_by` | PENDING |
| S4-020 | An open exposure is one that holds now; "Reading the past" (`as_of` without `known`) shows each day as it is known **now**, including retroactive effects of late scans and late `since` exploit flags. | `verify_stage4.py:check_known_and_as_of_history` | PENDING |
| S4-021 | A scan's `day` may be up to `14` days lower than the highest accepted `day` (`day >= max_day - 14`); any lower returns `409 stale_time`. | `verify_stage4.py:check_late_scans_and_last_scan_day` | PENDING |
| S4-022 | Every non-scan write endpoint keeps §3's strict `stale_time` rule (`day < highest_accepted_day` -> `409 stale_time`), including amendments, withdrawals, and acceptances. | `verify_stage4.py:check_late_scans_and_last_scan_day` | PENDING |
| S4-023 | A late scan with a lower `day` than another scan of the same deployment changes what that deployment runs only from its moment until the later scan (does not overwrite later scans). | `verify_stage4.py:check_late_scans_and_last_scan_day` | PENDING |
| S4-024 | Late scan triggers full moment-by-moment recalculation of that deployment's exposure intervals (opening, closing, reopening, `opened_day`, `version`, `via`, `fix_by`) against advisory revisions/withdrawals at each moment. | `verify_stage4.py:check_late_scans_and_last_scan_day` | PENDING |
| S4-025 | `last_scan_day` on a deployment is the highest `day` among that deployment's scans (not overwritten by a late scan with a lower `day`). | `verify_stage4.py:check_late_scans_and_last_scan_day` | PENDING |
| S4-026 | `GET /exposures` and `GET /summary` accept `known` together with `as_of`: integer day in `[as_of, highest_accepted_day]`. | `verify_stage4.py:check_known_and_as_of_history` | PENDING |
| S4-027 | Invalid `known` (non-int, `< as_of`, `> highest_accepted_day`) or `known` without `as_of` returns `422 validation_failed`. | `verify_stage4.py:check_known_and_as_of_history` | PENDING |
| S4-028 | Validation order: `known` is checked after `as_of` (which on `GET /exposures` is checked after `limit` and `after`). | `verify_stage4.py:check_known_and_as_of_history` | PENDING |
| S4-029 | With `known`, `GET /exposures` and `GET /summary` show day `as_of` as the service knew it at the end of day `known`: as if the only requests made were those accepted before it first accepted a request with `day > known`. | `verify_stage4.py:check_known_and_as_of_history` | PENDING |
| S4-030 | `GET /exposures?as_of=A&known=K` and `GET /summary?as_of=A&known=K` exclude late scans, amendments, withdrawals, late `since` flags, and acceptances accepted after the first request with `day > K`. | `verify_stage4.py:check_known_and_as_of_history` | PENDING |
| S4-031 | `POST /acceptances` (team for own deployments, or ops; `403 forbidden` for feed/scanner) takes `deployment_id`, `advisory_id`, `until`, `day`, returns `201 {"acceptance": {"deployment_id", "advisory_id", "from": day, "until"}}`. | `verify_stage4.py:check_acceptances_and_rule4` | PENDING |
| S4-032 | `until` is a day integer `>= day` (else `422 validation_failed`); unknown deployment or another team's deployment to a team caller returns `404 not_found`. | `verify_stage4.py:check_acceptances_and_rule4` | PENDING |
| S4-033 | An advisory to which the deployment has no open exposure (including an unknown advisory or withdrawn advisory) returns `409 not_exposed`. | `verify_stage4.py:check_acceptances_and_rule4` | PENDING |
| S4-034 | `POST /acceptances` is idempotent as in §12 (missing key -> `422 validation_failed`; replay -> same `201`; body mismatch -> `409 idempotency_key_reuse`). | `verify_stage4.py:check_acceptances_and_rule4` | PENDING |
| S4-035 | An exposure is accepted on day `d` when an acceptance for its `(deployment_id, advisory_id)` satisfies `from <= d <= until`. Every exposure record carries `accepted_until`: highest `until` among acceptances covering the day read, or `null`. | `verify_stage4.py:check_acceptances_and_rule4` | PENDING |
| S4-036 | On a day an exposure is accepted, `overdue` is `false` and its §11 weight is `0` (in `GET /summary` `risk` and `as_of`/`known` reads). Before `from` and after `until`, it is unaccepted (`accepted_until: null`, normal `overdue` and weight). | `verify_stage4.py:check_acceptances_and_rule4` | PENDING |
| S4-037 | Rule 4 restated: planning does not count an exposure accepted on the plan's day (`from <= plan_day <= until`). Starting policy leaves every open exposure accepted on the plan's day off the list. | `verify_stage4.py:check_acceptances_and_rule4` | PENDING |
| S4-038 | Upgrades that fail: when a planned upgrade fails, the deployment keeps running its previous version; scanner reports a change only when one occurred (§8). Service must not assume planned upgrades succeeded without a scan. | `verify_stage4.py:volume_180d_stage4_and_timing` + private scorer (`interrupted` & `FAILED_SHARE`) | PENDING |
| S4-039 | `POST /_test/import` accepts a Stage 3 exported document: advisories have never been amended/withdrawn (`amended_day: null`, `withdrawn_day: null`), no acceptances, quarter continues from where export left off, pre-export idempotency responses repeat identically. | `verify_stage4.py:check_upgrade_from_stage3_export` | PENDING |
| S4-040 | After importing a Stage 3 export, a scan dated `< highest_day_in_document` returns `409 stale_time`, and `known < highest_day_in_document` returns `422 validation_failed`. | `verify_stage4.py:check_upgrade_from_stage3_export` | PENDING |
| S4-041 | Stage 4 export/import round-trip preserves amendments, withdrawals, late scans, `known` prefix history, acceptances, `amended_day`, `withdrawn_day`, `accepted_until`, `last_scan_day`, and idempotency responses. Invalid import returns `422 validation_failed`. | `verify_stage4.py:check_export_import_stage4` | PENDING |
| S4-042 | Concurrency: up to 50 concurrent mixed requests (amendments, acceptances, `known`+`as_of` reads, plans, late scans) produce no 5xx, no lost updates, no corrupted moment histories, and correct idempotent replays. | `verify_stage4.py:check_concurrency_50_stage4` | PENDING |
| S4-043 | Durability: `SIGKILL` restart preserves amendments, withdrawals, acceptances, late-scan moment histories, `known` reads, and idempotency responses. | `verify_stage4.py:check_durability_sigkill_stage4` | PENDING |
| S4-044 | Stage 4 max volume & latency (20 teams, 300 deps, 100 pkgs across 4 ecosystems w/ deps, <=3,000 releases, 600 advisories, <=30 pkgs/dep, 180 days with amendments, withdrawals, late `since` flags, late scans up to 14d, acceptances, failed upgrades, and `known`+`as_of` reads): `<= 0.5 s` half-limit / `<= 1.0 s` hard limit per request (`10 s` reset/import). | `verify_stage4.py:volume_180d_stage4_and_timing` | PENDING |
| S4-045 | Stage 4 planning policy quality (quarter loss): private verifier scorer evaluates full-size `standard`, `shared`, `staggered`, `dense_deps`, and `interrupted` profiles on separate `validation` set and single post-freeze `held_out` run using true running state, true exploitation start (`truly`), `severity_on(day)`, and excluding accepted exposures. | Private scorer `C:\df\r7\work\scorer-s4\score_stage4.py` (stays with verifier) | PENDING |
| S4-046 | Delivery & repo hygiene: `stage-4/` contains source files, `Dockerfile`, `RUN.md`; `stage-1/`, `stage-2/`, `stage-3/` untouched vs locked tags; official checker `--stage 4 --mode isolated` passes stages 1/2/3/4 cumulatively; Stage 1–3 regressions accounted for (new advisory fields `amended_day`/`withdrawn_day`, exposure field `accepted_until`). | Official checker + `git diff` + Stage 1–3 regressions | PENDING |

## Stage 4 Grader Contract (Verified from `~/darkfactory/starfield` in WSL `Ubuntu-24.04`)

- **Command:** `cd ~/darkfactory/starfield && .venv/bin/python -m harness run --track exposure --repo /mnt/c/df/r7/perfect-dark-factory --stage 4 --mode isolated --out /mnt/c/df/r7/work/checks/s4-<tag>` (output directory must not exist; note: pass clean clone `/mnt/c/df/r7/work/<clean-clone>` when checking a specific commit).
- **Cumulative suites & upgrade sources:** Runs Stage 1 (`stage_1/test_sample.py`), Stage 2 (`stage_2/test_sample.py`, `upgrade_sources["2"] = stage-1/`), Stage 3 (`stage_3/test_sample.py`, `upgrade_sources["3"] = stage-2/`), and Stage 4 (`stage_4/test_sample.py`, `upgrade_sources["4"] = stage-3/`). Verified directly from Stage 3 `report.json` (`upgrade_sources["4"]` points to `stage-3`).
- **Container & timeouts:** `docker build -f stage-4/Dockerfile stage-4`; `-e PORT=8080 --cpus 2 --memory 3g`, internal network (no runtime internet). `GET /health` 200 within 60 s. Per-request timeout `1.0 s` (`10 s` for `/_test/reset` and `/_test/import`). Restarts via `docker restart --signal KILL`.
- **Stage 4 world & scoring semantics (`challenges/exposure/test/world_4.py` and `stage_4/test_sample.py`):**
  - Constants: `LATE = 14`, `LATE_SHARE = 0.08`, `FAILED_SHARE = 0.1`, `ACCEPTED_SHARE = 0.15` (low-severity `< 40` exposures open `>= 7` days accepted for 30 days), `KNOWN = (0, 4, 9)` (`known` days are `3 mod 7`, `as_of = known - back`), `LATE_FLAG_SHARE = 0.35` (exploit flags sent 1–7 days after exploitation began with `since`).
  - Generator (`world_4.Quarter.advisory`): `roll < 0.12` (when a later release exists) schedules a `ranges` amendment advancing `fixed`; `roll < 0.22` schedules a `severity` amendment (`±10..30`, clamped `0..100`); `roll < 0.26` schedules a `withdrawal`.
  - Profiles: `PROFILES = ("standard", "shared", "staggered", "dense_deps", "interrupted")` (`interrupted` uses `shared` bundles plus `unavailable_teams` blocking half the teams for 4-day windows starting every 12 days).
  - Moment tracking (`rebuild` / `moment`): replays scans `(day, seq, running)`, advisory revisions `(day, seq, ranges, severity)`, and withdrawals `(day, seq)` in `(day, seq)` order; ignores advisory events before a deployment's first scan; closes and reopens exposures cleanly when coverage toggles (even on the same day).
  - `rows_at(day)` fields: `fix_by = fix_by(opened_day, severity_on(advisory_id, day))`, `exploited = exploited_day is not None and exploited_day <= day`, `overdue = day > due and until is None`, `accepted_until = max(until)` over acceptances with `from <= day <= until` (or `None`).
  - `risk(day, exposures, truth=False, flags=None)`: skips accepted exposures (`until(...) is not None`), multiplies `weight(criticality(day), severity_on(day), exploited_day(truth), day, due)` where `truth=True` uses `truly` exploitation start day even before the delayed `since` flag arrived.
  - `audit`: runs `world_3.audit` then checks `world_3.past(world, as_of, known)` for every `(known, as_of)` recorded.
  - Note on `stage_4/test_sample.py`: 6 smoke tests covering amendment, withdrawal (`409 withdrawn`), late scan (`409 stale_time` at day 5 when max day is 20), acceptance (`risk == 0` today, `50` at `as_of=4`), `exploited` with `since`, and a 28-day small quarter simulation (`sim.audit(played, days="all")`).

## Verification Result - Stage 4 Baseline Verdict (`6189d30fe8b343f58158f621f23d1c264b2cede5`)

- **Verdict:** **BLOCKED** (single surgical defect: `S4-039` / `S4-017` Stage 3 import floor-day reopen; all other checks, official grader, volume, UI, and 5-profile validation scorer PASS)
- **Checked product revision:** `6189d30fe8b343f58158f621f23d1c264b2cede5` (branch `stage-4-impl`, parent `84b49d9179d8cb5d3c682908b39c3b694c267c4d`)
- **Stage diffs & repo hygiene:**
  - `stage-1/` vs `stage-1-locked`: **empty**.
  - `stage-2/` vs `stage-2-locked`: **empty**.
  - `stage-3/` vs `stage-3-locked`: **empty**.
  - `notes/` diff vs `84b49d9179d8cb5d3c682908b39c3b694c267c4d`: only `notes/state/reserve.md` and `notes/usage/reserve.md`.
- **Blocking defect (`S4-039` / `S4-017` — `s3_import_same_day_reopen`):**
  - Repro: import a Stage 3 export whose highest `day` is `20` containing open exposure `(d1, A1)` with `opened_day=5`. On day `20` (valid, not `< 20`), scan `d1` with fixed version `1.1.0` (closes `(d1, A1)`), then scan `d1` with vulnerable version `1.0.0` (reopens `(d1, A1)`).
  - Expected: `opened_day == 20`. Actual: `opened_day == 5`.
  - Root cause: `stage-4/server.py` lines `327` (`recompute_pair`) and `1053` (`interval_opened`) overwrite the computed start day with `IMPORTED_OPENED[(did, aid)]` whenever `start <= floor` / `result <= floor` (`20 <= 20`). Fix: apply `IMPORTED_OPENED` only when the interval's opening moment is the synthetic imported moment (`seq == 0`), or track `start_seq == 0`.
- **Official checker (`--track exposure --repo /mnt/c/df/r7/work/clean-s4-6189d30f --stage 4 --mode isolated --out /mnt/c/df/r7/work/checks/s4-6189d30f`):** `state: "completed"`, `run_id: "918839a9fd2e47fba631bb756196280f"`, Stage 1 `8/8`, Stage 2 `12/12`, Stage 3 `6/6`, Stage 4 `6/6`, `highest_contiguous: 4`, `claimed_stage: "4"`, `leaks: 0`, `fabrications: 0`.
- **No-network smoke (`--network none`):** `/health` HTTP `200`, `/dashboard` HTTP `200` (`NONET_OK 200 200`).
- **Independent Stage 4 suite (`notes/verify_stage4.py`, fresh `--cpus 2 --memory 3g`):**
  - `functional`: **`7/7 PASS`** (`amendments_and_withdrawals`, `late_exploited_since`, `exposures_over_time_and_fix_by`, `late_scans_and_last_scan_day`, `known_and_as_of_history`, `acceptances_and_rule4`, `export_import_stage4`).
  - `upgrade`: **`1/1 PASS`** (`upgrade_from_stage3_export`).
  - `concurrency`: **`1/1 PASS`** (`concurrency_50_stage4`, 50 threads, 0 errors).
  - `durability`: **`1/1 PASS`** (`durability_sigkill_stage4`, `docker restart --signal KILL`).
  - `volume`: **`1/1 PASS`** (`102.78 s`, `180` days, `1900` releases, `540` advisories, `8966` timed requests, slowest **`166.44 ms`** `GET /summary?as_of` day 160, `POST /plans` max `70.0 ms`, `GET /exposures?as_of&known` max `85.78 ms`, `over_0.5s=0`, `over_1.0s=0`).
- **Extra independent edge probes (`probe_s4_edges.py`):** `7/8 PASS`, **`1 FAIL`** (`s3_import_same_day_reopen`). Passing: `known_check_order_and_rbac`, `known_excludes_late_exploited_since`, `acceptance_on_withdrawn_and_rbac`, `acceptance_suppresses_overdue_and_plan`, `same_day_scan_amend_moment_order`, `stage4_amendment_eco_validation`, `known_after_late_scan_on_later_day`.
- **Regressions:**
  - Stage 3 (`verify_stage3_corrected.py --mode functional`): **`6/6 PASS`**.
  - Stage 2 (`verify_stage2_de24207.py --mode functional`): `9/10 PASS` (sole expected strict dict-equality diff at `ecosystems_isolation_and_ordering`).
  - Dashboard UI (`verify_stage2_ui_828fcdf.py` via `df-harness-runner`): **`7/7 PASS`** (9 screenshots, `off_origin_requests: []`, `page_errors: []`; pixel-raster viewing unavailable in ACP bridge).
- **Private Stage 4 loss scorer — baseline `validation` set (full-size 180-day profiles; `held_out` NOT run; `C:\df\r7\work\scorer-s4-6189d30f\validation.json`):**
  - `standard`: `loss=1585960405` (`told=1582802351`), `requests_timed=8864`, slowest `290.04 ms` (`GET /exposures?as_of&known`), `POST /plans` max `111.44 ms`, `GET /exposures?as_of&known` max `290.04 ms`, `GET /summary?as_of&known` max `187.9 ms`, `over_0.5s=0`, `over_1.0s=0`
  - `shared`: `loss=2168000279` (`told=2160673161`), `requests_timed=7548`, slowest `295.47 ms` (`GET /exposures?as_of&known`), `POST /plans` max `193.43 ms`, `GET /exposures?as_of&known` max `295.47 ms`, `GET /summary?as_of&known` max `230.85 ms`, `over_0.5s=0`, `over_1.0s=0`
  - `staggered`: `loss=1715241609` (`told=1711415914`), `requests_timed=9210`, slowest `298.834 ms` (`GET /exposures?as_of&known`), `POST /plans` max `202.91 ms`, `GET /exposures?as_of&known` max `298.83 ms`, `GET /summary?as_of&known` max `286.3 ms`, `over_0.5s=0`, `over_1.0s=0`
  - `dense_deps`: `loss=2323226425` (`told=2318806734`), `requests_timed=8619`, slowest `314.328 ms` (`GET /summary?as_of&known`), `POST /plans` max `249.88 ms`, `GET /exposures?as_of&known` max `274.92 ms`, `GET /summary?as_of&known` max `314.33 ms`, `over_0.5s=0`, `over_1.0s=0`
  - `interrupted`: `loss=1599702661` (`told=1591378382`), `requests_timed=7971`, slowest `261.027 ms` (`GET /summary?as_of&known`), `POST /plans` max `221.14 ms`, `GET /exposures?as_of&known` max `184.94 ms`, `GET /summary?as_of&known` max `261.03 ms`, `over_0.5s=0`, `over_1.0s=0`
  - **Aggregate validation `TOTAL_LOSS`:** **`9392131379`** | **Overall max request:** **`314.328 ms`** (`over_0.5s_total=0`, `over_1.0s_total=0`).
  - Observation (non-blocking): `GET /exposures?as_of&known` and `GET /summary?as_of&known` peaked at `261-314 ms` across full-size profiles (`~186 ms` headroom under `500 ms`), driven by recomputing historical intervals across all deployments/advisories.
- **Non-blocking NOTEs retained:** `S1-066` unkeyed SHA-256 export checksum; `s3_import_same_day_reopen` is blocking until fixed.
- **Cleanup:** Zero `r7-verifier-*` containers or images remain.
