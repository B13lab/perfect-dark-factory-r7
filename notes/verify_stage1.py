#!/usr/bin/env python3
"""Independent Stage 1 verification suite for the Exposure service.

Pure Python standard library (no third-party dependencies).
Covers requirements in notes/requirements.md:
  - functional: API contracts, auth, check order, validation, pagination,
                exposures, plans (rules 1-5), risk/summary, idempotency,
                export/import, and edge cases.
  - concurrency: up to 50 concurrent in-flight requests (idempotent races and
                 mixed read/write load).
  - volume: full spec §2 scale (20 teams, 300 deployments, 100 packages,
            up to 3,000 releases, 600 advisories, 30 pkgs/deployment, 180 days)
            with per-endpoint timing and exact loss accounting (§11).
  - durability: SIGKILL restart hook (--restart-cmd) verifying durability of
                all accepted state, token rotations, and idempotency replays.

Raw output JSON is written outside the repository via --out-dir.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import hmac
import http.client
import json
import math
import pathlib
import random
import re
import subprocess
import sys
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable


REQUEST_LIMIT_S = 1.0
HALF_LIMIT_S = 0.5
RESET_LIMIT_S = 10.0
HEALTH_LIMIT_S = 60.0

VERSION_RE = re.compile(r"^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$")
BANDS = ((90, 7), (70, 30), (40, 90), (0, 180))


def parse_version(v: str) -> tuple[int, int, int]:
    m = VERSION_RE.fullmatch(v)
    if not m:
        raise ValueError(f"invalid version: {v!r}")
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def version_in_ranges(v: str, ranges: list[dict[str, str | None]]) -> bool:
    at = parse_version(v)
    for r in ranges:
        intro = r["introduced"]
        fixed = r["fixed"]
        if (intro is None or at >= parse_version(intro)) and (
            fixed is None or at < parse_version(fixed)
        ):
            return True
    return False


def fix_by_day(opened_day: int, severity: int) -> int:
    for floor, days in BANDS:
        if severity >= floor:
            return opened_day + days
    raise AssertionError(f"unexpected severity {severity}")


def exposure_weight(
    criticality: int, severity: int, exploited_day: int | None, day: int, fix_by: int
) -> int:
    mult_exp = 10 if (exploited_day is not None and exploited_day <= day) else 1
    mult_due = 5 if day > fix_by else 1
    return criticality * severity * mult_exp * mult_due


@dataclass
class HttpResponse:
    status: int
    body_text: str
    elapsed_s: float
    headers: dict[str, str]

    def json(self) -> Any:
        return json.loads(self.body_text)


class HttpClient:
    def __init__(self, base_url: str, default_timeout: float = REQUEST_LIMIT_S):
        parsed = urllib.parse.urlsplit(base_url)
        if parsed.scheme not in ("http", "https"):
            raise ValueError(f"unsupported scheme in {base_url}")
        self.scheme = parsed.scheme
        self.host = parsed.hostname or "127.0.0.1"
        self.port = parsed.port or (443 if self.scheme == "https" else 80)
        self.base_path = parsed.path.rstrip("/")
        self.default_timeout = default_timeout

    def request(
        self,
        method: str,
        path: str,
        *,
        body: Any = None,
        raw_body: bytes | str | None = None,
        token: str | None = None,
        idempotency_key: str | None = None,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> HttpResponse:
        if timeout is None:
            timeout = self.default_timeout
        full_path = self.base_path + path
        if params:
            q = urllib.parse.urlencode(
                [(k, str(v)) for k, v in params.items() if v is not None]
            )
            if q:
                full_path = f"{full_path}?{q}"

        hdrs = dict(headers or {})
        if token is not None:
            hdrs["Authorization"] = f"Bearer {token}"
        if idempotency_key is not None:
            hdrs["Idempotency-Key"] = idempotency_key

        payload: bytes | None = None
        if raw_body is not None:
            payload = raw_body.encode("utf-8") if isinstance(raw_body, str) else raw_body
            hdrs.setdefault("Content-Type", "application/json")
        elif body is not None:
            payload = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")

        conn_cls = (
            http.client.HTTPSConnection
            if self.scheme == "https"
            else http.client.HTTPConnection
        )
        t0 = time.monotonic()
        conn = conn_cls(self.host, self.port, timeout=timeout)
        try:
            conn.request(method, full_path, body=payload, headers=hdrs)
            resp = conn.getresponse()
            data = resp.read()
            elapsed = time.monotonic() - t0
            resp_headers = {k.lower(): v for k, v in resp.getheaders()}
            return HttpResponse(
                status=resp.status,
                body_text=data.decode("utf-8", errors="replace"),
                elapsed_s=elapsed,
                headers=resp_headers,
            )
        finally:
            conn.close()


def new_key(prefix: str = "k") -> str:
    return f"{prefix}-{uuid.uuid4().hex}"


def assert_eq(actual: Any, expected: Any, msg: str = "") -> None:
    if actual != expected:
        raise AssertionError(
            f"{msg + ': ' if msg else ''}expected {expected!r}, got {actual!r}"
        )


def assert_true(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def assert_error(resp: HttpResponse, status: int, code: str, ctx: str = "") -> None:
    label = f"{ctx}: " if ctx else ""
    assert_true(
        resp.status == status,
        f"{label}expected HTTP {status} {code}, got HTTP {resp.status} body={resp.body_text[:400]!r}",
    )
    try:
        parsed = resp.json()
    except ValueError as exc:
        raise AssertionError(
            f"{label}error body not JSON: {resp.body_text[:400]!r}"
        ) from exc
    assert_true(
        isinstance(parsed, dict)
        and set(parsed.keys()) == {"error"}
        and isinstance(parsed["error"], dict)
        and set(parsed["error"].keys()) == {"code", "message"},
        f"{label}bad error envelope shape: {parsed!r}",
    )
    assert_true(
        parsed["error"]["code"] == code,
        f"{label}expected error.code={code!r}, got {parsed['error']['code']!r} body={parsed!r}",
    )
    assert_true(
        isinstance(parsed["error"]["message"], str) and len(parsed["error"]["message"]) > 0,
        f"{label}error.message must be non-empty string: {parsed!r}",
    )


def assert_status(resp: HttpResponse, status: int, ctx: str = "") -> Any:
    label = f"{ctx}: " if ctx else ""
    assert_true(
        resp.status == status,
        f"{label}expected HTTP {status}, got HTTP {resp.status} body={resp.body_text[:400]!r}",
    )
    if resp.body_text:
        return resp.json()
    return None


def small_fleet() -> dict[str, Any]:
    return {
        "teams": [
            {"team_id": "t1", "token": "tok-t1"},
            {"team_id": "t2", "token": "tok-t2"},
        ],
        "deployments": [
            {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0]},
            {"deployment_id": "d2", "team_id": "t2", "criticality": 5, "windows": [0, 3]},
            {
                "deployment_id": "d3",
                "team_id": "t1",
                "criticality": 1,
                "windows": [0, 1, 2, 3, 4, 5, 6],
            },
        ],
        "feed_token": "tok-feed",
        "scanner_token": "tok-scanner",
        "ops_token": "tok-ops",
    }


@dataclass
class CheckResult:
    name: str
    req_ids: list[str]
    status: str  # PASS | FAIL | SKIP
    detail: str = ""
    elapsed_s: float = 0.0
    notes: list[str] = field(default_factory=list)


class Suite:
    def __init__(self, client: HttpClient, restart_cmd: str | None = None):
        self.client = client
        self.restart_cmd = restart_cmd
        self.results: list[CheckResult] = []
        self.timings: list[dict[str, Any]] = []

    def reset(self, body: dict[str, Any] | None = None) -> None:
        r = self.client.request(
            "POST", "/_test/reset", body=body or small_fleet(), timeout=RESET_LIMIT_S
        )
        assert_true(
            r.status == 204, f"reset failed: {r.status} {r.body_text[:300]!r}"
        )

    def run_check(self, name: str, req_ids: list[str], fn: Callable[[], None]) -> None:
        t0 = time.monotonic()
        try:
            fn()
            self.results.append(
                CheckResult(name, req_ids, "PASS", elapsed_s=time.monotonic() - t0)
            )
        except Exception as exc:  # noqa: BLE001
            self.results.append(
                CheckResult(
                    name,
                    req_ids,
                    "FAIL",
                    detail=f"{type(exc).__name__}: {exc}",
                    elapsed_s=time.monotonic() - t0,
                )
            )

    def wait_healthy(self, timeout_s: float = HEALTH_LIMIT_S) -> float:
        deadline = time.monotonic() + timeout_s
        t0 = time.monotonic()
        last = "no response"
        while time.monotonic() < deadline:
            try:
                r = self.client.request("GET", "/health", timeout=2.0)
                if r.status == 200:
                    return time.monotonic() - t0
                last = f"HTTP {r.status}"
            except Exception as exc:  # noqa: BLE001
                last = f"{type(exc).__name__}: {exc}"
            time.sleep(0.25)
        raise AssertionError(f"GET /health did not return 200 in {timeout_s}s ({last})")

    # ------------------------------------------------------------------
    # Functional checks
    # ------------------------------------------------------------------
    def run_functional(self) -> None:
        self.run_check("health", ["S1-016"], self._chk_health)
        self.run_check("reset_contract", ["S1-019", "S1-020", "S1-021"], self._chk_reset)
        self.run_check("error_envelope_and_extra_fields", ["S1-017", "S1-018"], self._chk_envelope_extra)
        self.run_check("check_order", ["S1-022"], self._chk_order)
        self.run_check("auth_rbac_matrix", ["S1-023", "S1-024", "S1-025"], self._chk_rbac)
        self.run_check("token_rotation", ["S1-026", "S1-027", "S1-028", "S1-060"], self._chk_tokens)
        self.run_check("days_and_stale_time", ["S1-009", "S1-010", "S1-011"], self._chk_days)
        self.run_check("versions_and_ranges", ["S1-012", "S1-013", "S1-014"], self._chk_versions_ranges)
        self.run_check("names_and_ids", ["S1-015"], self._chk_names_ids)
        self.run_check("releases", ["S1-029", "S1-030"], self._chk_releases)
        self.run_check("advisories_and_exploit", ["S1-031", "S1-032", "S1-033", "S1-034", "S1-035"], self._chk_advisories)
        self.run_check("scans_deployments_changes", ["S1-001", "S1-036", "S1-037", "S1-038", "S1-039", "S1-040", "S1-041", "S1-042"], self._chk_scans_changes)
        self.run_check("exposures_lifecycle_fixby_overdue", ["S1-002", "S1-005", "S1-043", "S1-044", "S1-045", "S1-046", "S1-047"], self._chk_exposures_lifecycle)
        self.run_check("exposures_pagination_filtering", ["S1-048", "S1-049", "S1-050"], self._chk_exposures_pagination)
        self.run_check("plans_rules_3_4_and_boundaries", ["S1-003", "S1-004", "S1-051", "S1-052", "S1-053"], self._chk_plans)
        self.run_check("risk_and_summary", ["S1-054", "S1-055", "S1-056"], self._chk_summary_risk)
        self.run_check("idempotency_comprehensive", ["S1-058", "S1-059", "S1-060", "S1-061", "S1-062"], self._chk_idempotency)
        self.run_check("export_import_equivalence", ["S1-064", "S1-065", "S1-066"], self._chk_export_import)

    def _chk_health(self) -> None:
        r = self.client.request("GET", "/health", timeout=2.0)
        assert_eq(r.status, 200, "GET /health status")

    def _chk_reset(self) -> None:
        self.reset()
        # Verify clean state after reset
        s = assert_status(self.client.request("GET", "/summary", token="tok-ops"), 200)
        assert_eq(s["day"], 0, "day after reset")
        assert_eq(s["open_exposures"], 0, "open_exposures after reset")
        assert_eq(s["overdue"], 0, "overdue after reset")
        assert_eq(s["exploited_open"], 0, "exploited_open after reset")
        assert_eq(s["risk"], 0, "risk after reset")

        # Seed a release at day 5 so we can verify invalid reset changes nothing
        r = self.client.request(
            "POST",
            "/releases",
            token="tok-feed",
            idempotency_key="seed-rel",
            body={"package": "libz", "version": "1.0.0", "day": 5},
        )
        assert_status(r, 201, "seed release")

        bad_resets: list[tuple[str, Any]] = [
            ("dup_team", {**small_fleet(), "teams": [{"team_id": "t1", "token": "a"}, {"team_id": "t1", "token": "b"}]}),
            ("dup_deploy", {**small_fleet(), "deployments": [small_fleet()["deployments"][0], small_fleet()["deployments"][0]]}),
            ("dup_token_roles", {**small_fleet(), "scanner_token": "tok-feed"}),
            ("dup_token_team_role", {**small_fleet(), "feed_token": "tok-t1"}),
            ("empty_token", {**small_fleet(), "ops_token": ""}),
            ("empty_team_id", {**small_fleet(), "teams": [{"team_id": "", "token": "x"}]}),
            ("bad_crit_0", {**small_fleet(), "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 0, "windows": [0]}]}),
            ("bad_crit_6", {**small_fleet(), "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 6, "windows": [0]}]}),
            ("bad_crit_bool", {**small_fleet(), "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": True, "windows": [0]}]}),
            ("empty_windows", {**small_fleet(), "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": []}]}),
            ("dup_windows", {**small_fleet(), "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [1, 1]}]}),
            ("window_7", {**small_fleet(), "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [7]}]}),
            ("window_neg", {**small_fleet(), "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [-1]}]}),
            ("unknown_team", {**small_fleet(), "deployments": [{"deployment_id": "d1", "team_id": "nope", "criticality": 3, "windows": [0]}]}),
            ("extra_top_field", {**small_fleet(), "extra": 1}),
            ("extra_team_field", {**small_fleet(), "teams": [{"team_id": "t1", "token": "tok-t1", "extra": 1}]}),
            ("extra_deploy_field", {**small_fleet(), "deployments": [{**small_fleet()["deployments"][0], "extra": 1}]}),
        ]
        for label, bad in bad_resets:
            resp = self.client.request("POST", "/_test/reset", body=bad, timeout=RESET_LIMIT_S)
            assert_error(resp, 422, "validation_failed", f"reset {label}")

        # Verify state unchanged after failed resets
        s2 = assert_status(self.client.request("GET", "/summary", token="tok-ops"), 200)
        assert_eq(s2["day"], 5, "day preserved after failed resets")
        dup = self.client.request(
            "POST",
            "/releases",
            token="tok-feed",
            idempotency_key="new-k",
            body={"package": "libz", "version": "1.0.0", "day": 5},
        )
        assert_error(dup, 409, "already_released", "release preserved after failed resets")

        # Malformed JSON on reset
        bad_json = self.client.request("POST", "/_test/reset", raw_body="{not json", timeout=RESET_LIMIT_S)
        assert_error(bad_json, 422, "validation_failed", "reset malformed json")

        # Valid reset wipes state and resets day to 0
        self.reset()
        s3 = assert_status(self.client.request("GET", "/summary", token="tok-ops"), 200)
        assert_eq(s3["day"], 0, "day back to 0 after valid reset")
        rel_again = self.client.request(
            "POST",
            "/releases",
            token="tok-feed",
            idempotency_key="seed-rel",
            body={"package": "libz", "version": "1.0.0", "day": 0},
        )
        assert_status(rel_again, 201, "release and idempotency cleared on reset")

    def _chk_envelope_extra(self) -> None:
        self.reset()
        # Extra field on release
        r = self.client.request(
            "POST", "/releases", token="tok-feed", idempotency_key="ef1",
            body={"package": "libz", "version": "1.0.0", "day": 0, "foo": 1},
        )
        assert_error(r, 422, "validation_failed", "release extra field")
        # Extra field inside advisory.ranges[]
        r = self.client.request(
            "POST", "/advisories", token="tok-feed", idempotency_key="ef2",
            body={
                "advisory_id": "A1", "package": "libz", "severity": 50, "likelihood": 10, "day": 0,
                "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0", "extra": "x"}],
            },
        )
        assert_error(r, 422, "validation_failed", "advisory range extra field")
        # Extra field inside scan.packages[]
        r = self.client.request(
            "POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key="ef3",
            body={"day": 0, "packages": [{"package": "libz", "version": "1.0.0", "extra": 1}]},
        )
        assert_error(r, 422, "validation_failed", "scan package extra field")
        # Extra field on exploited, changes, plans, tokens
        for path, tok, body in [
            ("/advisories/A1/exploited", "tok-feed", {"day": 0, "extra": 1}),
            ("/deployments/d1/changes", "tok-ops", {"day": 0, "criticality": 2, "extra": 1}),
            ("/plans", "tok-ops", {"day": 0, "slots": 1, "extra": 1}),
            ("/tokens", "tok-ops", {"role": "feed", "token": "newf", "day": 0, "extra": 1}),
        ]:
            if path == "/advisories/A1/exploited":
                assert_status(
                    self.client.request(
                        "POST", "/advisories", token="tok-feed", idempotency_key="ef-adv",
                        body={
                            "advisory_id": "A1", "package": "libz", "severity": 50,
                            "likelihood": 10, "day": 0,
                            "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
                        },
                    ),
                    201,
                )
            rr = self.client.request("POST", path, token=tok, idempotency_key=new_key(), body=body)
            assert_error(rr, 422, "validation_failed", f"extra field {path}")

        # Non-JSON / wrong JSON type bodies
        for raw in ["", "null", "[]", "123", "{bad"]:
            rr = self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), raw_body=raw)
            assert_error(rr, 422, "validation_failed", f"malformed body {raw!r}")

    def _chk_order(self) -> None:
        """Spec §4 order: token -> permission -> path ids -> body -> repeated key -> stale_time -> state."""
        self.reset()
        # Advance highest accepted day to 10
        assert_status(
            self.client.request(
                "POST", "/releases", token="tok-feed", idempotency_key="ord-seed",
                body={"package": "libz", "version": "1.0.0", "day": 10},
            ),
            201,
        )
        # Seed advisory A1 at day 10
        assert_status(
            self.client.request(
                "POST", "/advisories", token="tok-feed", idempotency_key="ord-a1",
                body={
                    "advisory_id": "A1", "package": "libz", "severity": 50,
                    "likelihood": 10, "day": 10,
                    "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
                },
            ),
            201,
        )
        # 1. token before everything (wrong path, bad body, missing key)
        r = self.client.request("POST", "/deployments/NOPE/scans", raw_body="{bad")
        assert_error(r, 401, "unauthenticated", "order 1: no token vs all")
        r = self.client.request("POST", "/deployments/NOPE/scans", token="bogus", raw_body="{bad")
        assert_error(r, 401, "unauthenticated", "order 1: bad token vs all")

        # 2. permission before path id, body, key
        r = self.client.request("POST", "/deployments/NOPE/scans", token="tok-feed", raw_body="{bad")
        assert_error(r, 403, "forbidden", "order 2: forbidden vs path/body/key")

        # 3. path id before body, key, stale_time
        r = self.client.request("POST", "/deployments/NOPE/scans", token="tok-scanner", raw_body="{bad")
        assert_error(r, 404, "not_found", "order 3: path id vs body/key")

        # 4. body before idempotency key and stale_time
        r = self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", raw_body="{bad")
        assert_error(r, 422, "validation_failed", "order 4: body vs missing key")

        # 5. repeated key before stale_time (and missing key is 422 before stale_time)
        r = self.client.request(
            "POST", "/releases", token="tok-feed",
            body={"package": "libz", "version": "1.0.0", "day": 0},
        )
        assert_error(r, 422, "validation_failed", "order 5a: missing key vs stale_time")

        r = self.client.request(
            "POST", "/releases", token="tok-feed", idempotency_key="ord-seed",
            body={"package": "libz", "version": "1.0.0", "day": 10},
        )
        assert_status(r, 201, "order 5b: replay returns original")

        # Replay of an earlier request with lower day after day rose to 15
        assert_status(
            self.client.request(
                "POST", "/releases", token="tok-feed", idempotency_key="ord-15",
                body={"package": "libz", "version": "1.1.0", "day": 15},
            ),
            201,
        )
        r = self.client.request(
            "POST", "/releases", token="tok-feed", idempotency_key="ord-seed",
            body={"package": "libz", "version": "1.0.0", "day": 10},
        )
        assert_status(r, 201, "order 5c: replay before stale_time")

        # Reused key with different body on stale day -> idempotency_key_reuse before stale_time
        r = self.client.request(
            "POST", "/releases", token="tok-feed", idempotency_key="ord-seed",
            body={"package": "libz", "version": "9.9.9", "day": 1},
        )
        assert_error(r, 409, "idempotency_key_reuse", "order 5d: key reuse before stale_time")

        # 6. stale_time before state conflict
        r = self.client.request(
            "POST", "/releases", token="tok-feed", idempotency_key="ord-stale-dup",
            body={"package": "libz", "version": "1.0.0", "day": 1},
        )
        assert_error(r, 409, "stale_time", "order 6: stale_time before already_released")

        # 7. state conflict when day >= highest
        r = self.client.request(
            "POST", "/releases", token="tok-feed", idempotency_key="ord-dup",
            body={"package": "libz", "version": "1.0.0", "day": 15},
        )
        assert_error(r, 409, "already_released", "order 7: state conflict")

    def _chk_rbac(self) -> None:
        self.reset()
        # Seed advisory for GET /advisories/{id}
        assert_status(
            self.client.request(
                "POST", "/advisories", token="tok-feed", idempotency_key="rb-a1",
                body={
                    "advisory_id": "A1", "package": "libz", "severity": 50,
                    "likelihood": 10, "day": 0,
                    "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
                },
            ),
            201,
        )
        # Missing / invalid auth on every non-health non-_test endpoint
        endpoints = [
            ("POST", "/tokens", {"role": "feed", "token": "x1", "day": 0}),
            ("POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 0}),
            ("POST", "/advisories", {"advisory_id": "A2", "package": "libz", "ranges": [{"introduced": None, "fixed": None}], "severity": 10, "likelihood": 10, "day": 0}),
            ("POST", "/advisories/A1/exploited", {"day": 0}),
            ("GET", "/advisories/A1", None),
            ("POST", "/deployments/d1/scans", {"day": 0, "packages": []}),
            ("GET", "/deployments/d1", None),
            ("POST", "/deployments/d1/changes", {"day": 0, "criticality": 2}),
            ("GET", "/exposures", None),
            ("POST", "/plans", {"day": 0, "slots": 1}),
            ("GET", "/summary", None),
        ]
        for method, path, body in endpoints:
            r = self.client.request(method, path, body=body, idempotency_key=new_key() if method == "POST" else None)
            assert_error(r, 401, "unauthenticated", f"no auth {method} {path}")
            r = self.client.request(method, path, token="wrong", body=body, idempotency_key=new_key() if method == "POST" else None)
            assert_error(r, 401, "unauthenticated", f"bad auth {method} {path}")

        # Forbidden checks
        forbid = [
            ("tok-scanner", "POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 0}),
            ("tok-ops", "POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 0}),
            ("tok-t1", "POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 0}),
            ("tok-ops", "POST", "/advisories", {"advisory_id": "A2", "package": "libz", "ranges": [{"introduced": None, "fixed": None}], "severity": 10, "likelihood": 10, "day": 0}),
            ("tok-scanner", "POST", "/advisories/A1/exploited", {"day": 0}),
            ("tok-ops", "POST", "/advisories/A1/exploited", {"day": 0}),
            ("tok-feed", "GET", "/advisories/A1", None),
            ("tok-scanner", "GET", "/advisories/A1", None),
            ("tok-t1", "GET", "/advisories/A1", None),
            ("tok-feed", "POST", "/deployments/d1/scans", {"day": 0, "packages": []}),
            ("tok-ops", "POST", "/deployments/d1/scans", {"day": 0, "packages": []}),
            ("tok-t1", "POST", "/deployments/d1/scans", {"day": 0, "packages": []}),
            ("tok-feed", "GET", "/deployments/d1", None),
            ("tok-scanner", "GET", "/deployments/d1", None),
            ("tok-feed", "POST", "/deployments/d1/changes", {"day": 0, "criticality": 2}),
            ("tok-scanner", "POST", "/deployments/d1/changes", {"day": 0, "criticality": 2}),
            ("tok-t1", "POST", "/deployments/d1/changes", {"day": 0, "criticality": 2}),
            ("tok-feed", "GET", "/exposures", None),
            ("tok-scanner", "GET", "/exposures", None),
            ("tok-feed", "POST", "/plans", {"day": 0, "slots": 1}),
            ("tok-scanner", "POST", "/plans", {"day": 0, "slots": 1}),
            ("tok-t1", "POST", "/plans", {"day": 0, "slots": 1}),
            ("tok-feed", "GET", "/summary", None),
            ("tok-scanner", "GET", "/summary", None),
            ("tok-t1", "GET", "/summary", None),
            ("tok-feed", "POST", "/tokens", {"role": "feed", "token": "z", "day": 0}),
            ("tok-scanner", "POST", "/tokens", {"role": "feed", "token": "z", "day": 0}),
            ("tok-t1", "POST", "/tokens", {"role": "feed", "token": "z", "day": 0}),
        ]
        for tok, method, path, body in forbid:
            r = self.client.request(method, path, token=tok, body=body, idempotency_key=new_key() if method == "POST" else None)
            assert_error(r, 403, "forbidden", f"{tok} {method} {path}")

        # Team isolation: 404, not 403
        assert_status(self.client.request("GET", "/deployments/d1", token="tok-t1"), 200)
        assert_error(self.client.request("GET", "/deployments/d2", token="tok-t1"), 404, "not_found", "other team deployment")
        assert_error(self.client.request("GET", "/exposures", token="tok-t1", params={"deployment_id": "d2"}), 404, "not_found", "other team exposures")
        assert_status(self.client.request("GET", "/deployments/d2", token="tok-ops"), 200)

    def _chk_tokens(self) -> None:
        self.reset()
        # Bad bodies
        for bad in [
            {"token": "t-new", "day": 0},
            {"role": "feed", "team_id": "t1", "token": "t-new", "day": 0},
            {"role": "ops", "token": "t-new", "day": 0},
            {"role": "team", "token": "t-new", "day": 0},
            {"role": "feed", "token": "", "day": 0},
            {"team_id": "unknown-team", "token": "t-new", "day": 0},
        ]:
            expected_status = 404 if bad.get("team_id") == "unknown-team" else 422
            expected_code = "not_found" if expected_status == 404 else "validation_failed"
            r = self.client.request("POST", "/tokens", token="tok-ops", idempotency_key=new_key(), body=bad)
            assert_error(r, expected_status, expected_code, f"bad token req {bad}")

        # Taken token (current token of another caller)
        r = self.client.request("POST", "/tokens", token="tok-ops", idempotency_key=new_key(), body={"role": "feed", "token": "tok-ops", "day": 0})
        assert_error(r, 409, "token_taken", "taken by ops")

        # Seed a release under feed key 'shared-feed-key'
        assert_status(
            self.client.request(
                "POST", "/releases", token="tok-feed", idempotency_key="shared-feed-key",
                body={"package": "libz", "version": "1.0.0", "day": 1},
            ),
            201,
        )

        # Rotate feed token
        rot = self.client.request("POST", "/tokens", token="tok-ops", idempotency_key="rot-f", body={"role": "feed", "token": "feed-v2", "day": 2})
        body = assert_status(rot, 200, "rotate feed")
        assert_eq(body, {"token": {"role": "feed", "day": 2}}, "rotate response omits token")
        assert_true("feed-v2" not in rot.body_text, "token must not appear in response")

        # Old feed token is unknown (401)
        assert_error(
            self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": "2.0.0", "day": 2}),
            401, "unauthenticated", "old feed token",
        )
        # Old feed token cannot be reused by any caller
        assert_error(
            self.client.request("POST", "/tokens", token="tok-ops", idempotency_key=new_key(), body={"role": "scanner", "token": "tok-feed", "day": 2}),
            409, "token_taken", "previously held token",
        )
        # New feed token keeps old idempotency keys
        rep = self.client.request(
            "POST", "/releases", token="feed-v2", idempotency_key="shared-feed-key",
            body={"package": "libz", "version": "1.0.0", "day": 1},
        )
        assert_status(rep, 201, "idempotency key kept across rotation")
        reuse = self.client.request(
            "POST", "/releases", token="feed-v2", idempotency_key="shared-feed-key",
            body={"package": "libz", "version": "2.0.0", "day": 2},
        )
        assert_error(reuse, 409, "idempotency_key_reuse", "key reuse detected across rotation")

        # Rotate team token and scanner token
        rt = assert_status(
            self.client.request("POST", "/tokens", token="tok-ops", idempotency_key="rot-t1", body={"team_id": "t1", "token": "t1-v2", "day": 3}),
            200,
        )
        assert_eq(rt, {"token": {"team_id": "t1", "day": 3}}, "team rotate response")
        assert_error(self.client.request("GET", "/deployments/d1", token="tok-t1"), 401, "unauthenticated", "old team token")
        assert_status(self.client.request("GET", "/deployments/d1", token="t1-v2"), 200)

        rs = assert_status(
            self.client.request("POST", "/tokens", token="tok-ops", idempotency_key="rot-s", body={"role": "scanner", "token": "scan-v2", "day": 3}),
            200,
        )
        assert_eq(rs, {"token": {"role": "scanner", "day": 3}}, "scanner rotate response")
        assert_error(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={"day": 3, "packages": []}), 401, "unauthenticated")
        assert_status(self.client.request("POST", "/deployments/d1/scans", token="scan-v2", idempotency_key=new_key(), body={"day": 3, "packages": []}), 200)

    def _chk_days(self) -> None:
        self.reset()
        for bad_day in [-1, 1.5, "0", True, None]:
            r = self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": "1.0.0", "day": bad_day})
            assert_error(r, 422, "validation_failed", f"bad day {bad_day!r}")
        # Failed request must not raise highest day
        r = self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={"day": 50, "packages": [{"package": "libz", "version": "1.0.0"}]})
        assert_error(r, 409, "unknown_release", "failed high-day scan")
        assert_eq(assert_status(self.client.request("GET", "/summary", token="tok-ops"), 200)["day"], 0, "failed request must not raise day")

        assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": "1.0.0", "day": 10}), 201)
        assert_error(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": "1.1.0", "day": 9}), 409, "stale_time", "day 9 < 10")
        assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": "1.1.0", "day": 10}), 201)

    def _chk_versions_ranges(self) -> None:
        self.reset()
        for good in ["0.0.0", "1.9.0", "1.10.0", "999999999.0.1"]:
            r = self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": good, "day": 0})
            assert_status(r, 201, f"valid version {good}")
        for bad in ["01.0.0", "1.00.0", "1.2", "1.2.3.4", "1.2.3-rc1", "v1.2.3", "1000000000.0.0", "-1.0.0", "1. 2.3", "1.2.3\n", "", 123]:
            r = self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": bad, "day": 0})
            assert_error(r, 422, "validation_failed", f"invalid version {bad!r}")

        # Numeric comparison: 1.10.0 > 1.9.0
        assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
            "advisory_id": "AV", "package": "libz",
            "ranges": [{"introduced": "1.9.0", "fixed": "1.10.0"}],
            "severity": 50, "likelihood": 10, "day": 0,
        }), 201)
        assert_status(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={
            "day": 0, "packages": [{"package": "libz", "version": "1.9.0"}],
        }), 200)
        ex = assert_status(self.client.request("GET", "/exposures", token="tok-ops"), 200)
        assert_eq(len(ex["exposures"]), 1, "1.9.0 inside [1.9.0, 1.10.0)")
        assert_status(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={
            "day": 0, "packages": [{"package": "libz", "version": "1.10.0"}],
        }), 200)
        ex = assert_status(self.client.request("GET", "/exposures", token="tok-ops"), 200)
        assert_eq(len(ex["exposures"]), 0, "1.10.0 outside [1.9.0, 1.10.0)")

        # Invalid ranges
        bad_ranges = [
            [],
            [{"introduced": "1.0.0", "fixed": "2.0.0"}] * 11,
            [{"introduced": "2.0.0", "fixed": "2.0.0"}],
            [{"introduced": "3.0.0", "fixed": "2.0.0"}],
            [{"introduced": "01.0.0", "fixed": "2.0.0"}],
            [{"introduced": "1.0.0"}],
        ]
        for idx, rngs in enumerate(bad_ranges):
            r = self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
                "advisory_id": f"BADR-{idx}", "package": "libz", "ranges": rngs,
                "severity": 50, "likelihood": 10, "day": 0,
            })
            assert_error(r, 422, "validation_failed", f"bad ranges {idx}")

        # Open-ended ranges: null introduced, null fixed, both null, 10 ranges allowed
        for aid, rngs in [
            ("OPEN-L", [{"introduced": None, "fixed": "1.9.0"}]),
            ("OPEN-R", [{"introduced": "1.10.0", "fixed": None}]),
            ("OPEN-B", [{"introduced": None, "fixed": None}]),
            ("TEN", [{"introduced": f"{i}.0.0", "fixed": f"{i}.1.0"} for i in range(10)]),
        ]:
            assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
                "advisory_id": aid, "package": "libz", "ranges": rngs,
                "severity": 50, "likelihood": 10, "day": 0,
            }), 201, f"valid ranges {aid}")

    def _chk_names_ids(self) -> None:
        self.reset()
        for good_pkg in ["a", "a" * 64, "lib-0-z"]:
            assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": good_pkg, "version": "1.0.0", "day": 0}), 201)
        for bad_pkg in ["", "A", "lib_z", "lib.z", "-lib", "a" * 65, "lib z"]:
            r = self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": bad_pkg, "version": "1.0.0", "day": 0})
            assert_error(r, 422, "validation_failed", f"bad pkg {bad_pkg!r}")
        for good_id in ["A", "A" * 64, "CVE-2026_01.a:b"]:
            assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
                "advisory_id": good_id, "package": "a", "ranges": [{"introduced": None, "fixed": None}],
                "severity": 1, "likelihood": 1, "day": 0,
            }), 201)
        for bad_id in ["A" * 65, "bad/id", "bad id", "bad$id"]:
            r = self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
                "advisory_id": bad_id, "package": "a", "ranges": [{"introduced": None, "fixed": None}],
                "severity": 1, "likelihood": 1, "day": 0,
            })
            assert_error(r, 422, "validation_failed", f"bad advisory_id {bad_id!r}")

    def _chk_releases(self) -> None:
        self.reset()
        r = assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key="rel1", body={"package": "liba", "version": "1.0.0", "day": 2}), 201)
        assert_eq(r, {"release": {"package": "liba", "version": "1.0.0", "day": 2}}, "release response shape")
        dup = self.client.request("POST", "/releases", token="tok-feed", idempotency_key="rel2", body={"package": "liba", "version": "1.0.0", "day": 3})
        assert_error(dup, 409, "already_released", "duplicate release")

    def _chk_advisories(self) -> None:
        self.reset()
        # Package need not exist yet
        adv = assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key="a1", body={
            "advisory_id": "A1", "package": "unreleased-pkg",
            "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
            "severity": 75, "likelihood": 1000, "day": 3,
        }), 201)
        assert_eq(adv, {"advisory": {
            "advisory_id": "A1", "package": "unreleased-pkg",
            "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
            "severity": 75, "likelihood": 1000, "published_day": 3, "exploited_day": None,
        }}, "advisory response shape")
        # Duplicate advisory
        assert_error(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key="a2", body={
            "advisory_id": "A1", "package": "unreleased-pkg",
            "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
            "severity": 50, "likelihood": 0, "day": 3,
        }), 409, "already_exists", "dup advisory")
        # Severity & likelihood boundaries
        for bad_s in [-1, 101, 1.5, True]:
            assert_error(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
                "advisory_id": "AS", "package": "p", "ranges": [{"introduced": None, "fixed": None}],
                "severity": bad_s, "likelihood": 0, "day": 3,
            }), 422, "validation_failed", f"severity {bad_s!r}")
        for bad_l in [-1, 1001, 1.5, False]:
            assert_error(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
                "advisory_id": "AL", "package": "p", "ranges": [{"introduced": None, "fixed": None}],
                "severity": 0, "likelihood": bad_l, "day": 3,
            }), 422, "validation_failed", f"likelihood {bad_l!r}")
        # Exploit flag & repeat
        assert_error(self.client.request("POST", "/advisories/NOPE/exploited", token="tok-feed", idempotency_key=new_key(), body={"day": 4}), 404, "not_found")
        ex = assert_status(self.client.request("POST", "/advisories/A1/exploited", token="tok-feed", idempotency_key="ex1", body={"day": 9}), 200)
        assert_eq(ex["advisory"]["exploited_day"], 9, "exploited_day set")
        assert_error(self.client.request("POST", "/advisories/A1/exploited", token="tok-feed", idempotency_key="ex2", body={"day": 9}), 409, "already_exploited")
        got = assert_status(self.client.request("GET", "/advisories/A1", token="tok-ops"), 200)
        assert_eq(got["advisory"]["exploited_day"], 9, "GET advisory shows exploited_day")
        assert_error(self.client.request("GET", "/advisories/NOPE", token="tok-ops"), 404, "not_found")

    def _chk_scans_changes(self) -> None:
        self.reset()
        # Before scan: empty packages, last_scan_day is null
        d0 = assert_status(self.client.request("GET", "/deployments/d1", token="tok-ops"), 200)["deployment"]
        assert_eq(d0, {
            "deployment_id": "d1", "team_id": "t1", "criticality": 3,
            "windows": [0], "packages": [], "last_scan_day": None,
        }, "deployment before scan")

        for pkg in ("libz", "liba"):
            assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": pkg, "version": "1.0.0", "day": 0}), 201)

        # Duplicate package in scan
        assert_error(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={
            "day": 1, "packages": [{"package": "liba", "version": "1.0.0"}, {"package": "liba", "version": "1.0.0"}],
        }), 422, "validation_failed", "duplicate package in scan")

        # Unknown release
        assert_error(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={
            "day": 1, "packages": [{"package": "liba", "version": "9.9.9"}],
        }), 409, "unknown_release", "unreleased version")
        assert_error(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={
            "day": 1, "packages": [{"package": "missing", "version": "1.0.0"}],
        }), 409, "unknown_release", "unreleased package")

        # Packages returned in sorted package order
        sc = assert_status(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={
            "day": 2, "packages": [{"package": "libz", "version": "1.0.0"}, {"package": "liba", "version": "1.0.0"}],
        }), 200)["deployment"]
        assert_eq(sc["packages"], [{"package": "liba", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}], "sorted packages")
        assert_eq(sc["last_scan_day"], 2, "last_scan_day")

        # Empty scan clears packages
        sc2 = assert_status(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={
            "day": 3, "packages": [],
        }), 200)["deployment"]
        assert_eq(sc2["packages"], [], "empty scan clears packages")
        assert_eq(sc2["last_scan_day"], 3)

        # Changes validation and effect
        assert_error(self.client.request("POST", "/deployments/d1/changes", token="tok-ops", idempotency_key=new_key(), body={"day": 3}), 422, "validation_failed", "change without fields")
        ch = assert_status(self.client.request("POST", "/deployments/d1/changes", token="tok-ops", idempotency_key=new_key(), body={"day": 4, "criticality": 5}), 200)["deployment"]
        assert_eq((ch["criticality"], ch["windows"]), (5, [0]), "partial change criticality only")
        ch2 = assert_status(self.client.request("POST", "/deployments/d1/changes", token="tok-ops", idempotency_key=new_key(), body={"day": 5, "windows": [2, 5]}), 200)["deployment"]
        assert_eq((ch2["criticality"], ch2["windows"]), (5, [2, 5]), "partial change windows only")

    def _chk_exposures_lifecycle(self) -> None:
        self.reset()
        for v in ("1.0.0", "1.1.0", "1.2.0"):
            assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": v, "day": 0}), 201)
        # Test exact fix_by severity bands: 0, 39 (+180), 40, 69 (+90), 70, 89 (+30), 90, 100 (+7)
        bands = [
            ("S0", 0, 180), ("S39", 39, 180),
            ("S40", 40, 90), ("S69", 69, 90),
            ("S70", 70, 30), ("S89", 89, 30),
            ("S90", 90, 7), ("S100", 100, 7),
        ]
        # Scan first at day 10; publish advisories at day 12 -> opens via publication on day 12
        assert_status(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={
            "day": 10, "packages": [{"package": "libz", "version": "1.0.0"}],
        }), 200)
        for aid, sev, _ in bands:
            assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
                "advisory_id": aid, "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                "severity": sev, "likelihood": 10, "day": 12,
            }), 201)
        listed = assert_status(self.client.request("GET", "/exposures", token="tok-ops"), 200)["exposures"]
        by_id = {e["advisory_id"]: e for e in listed}
        for aid, _, delta in bands:
            assert_eq(by_id[aid]["opened_day"], 12, f"{aid} opened_day")
            assert_eq(by_id[aid]["fix_by"], 12 + delta, f"{aid} fix_by")
            assert_eq(by_id[aid]["overdue"], False, f"{aid} not overdue on day 12")

        # Update version while staying exposed (1.0.0 -> 1.1.0 on day 15): opened_day and fix_by unchanged
        assert_status(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={
            "day": 15, "packages": [{"package": "libz", "version": "1.1.0"}],
        }), 200)
        # Change deployment criticality on day 16: fix_by unchanged
        assert_status(self.client.request("POST", "/deployments/d1/changes", token="tok-ops", idempotency_key=new_key(), body={
            "day": 16, "criticality": 5, "windows": [1],
        }), 200)
        # Advance to day 19 (= 12 + 7): S90/S100 NOT overdue yet!
        assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": "1.3.0", "day": 19}), 201)
        listed19 = {e["advisory_id"]: e for e in assert_status(self.client.request("GET", "/exposures", token="tok-ops"), 200)["exposures"]}
        assert_eq(listed19["S90"]["version"], "1.1.0", "version updated while exposed")
        assert_eq(listed19["S90"]["opened_day"], 12, "opened_day fixed")
        assert_eq(listed19["S90"]["fix_by"], 19, "fix_by fixed")
        assert_eq(listed19["S90"]["overdue"], False, "day == fix_by is NOT overdue")

        # Advance to day 20 (> 19): S90 and S100 overdue
        assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": "1.4.0", "day": 20}), 201)
        listed20 = {e["advisory_id"]: e for e in assert_status(self.client.request("GET", "/exposures", token="tok-ops"), 200)["exposures"]}
        assert_eq(listed20["S90"]["overdue"], True, "day > fix_by IS overdue")
        assert_eq(listed20["S100"]["overdue"], True)
        assert_eq(listed20["S89"]["overdue"], False)

        # Close and reopen -> new exposure with new opened_day & fix_by
        assert_status(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={
            "day": 21, "packages": [{"package": "libz", "version": "1.2.0"}],
        }), 200)
        assert_eq(assert_status(self.client.request("GET", "/exposures", token="tok-ops"), 200)["exposures"], [], "all closed")
        assert_status(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={
            "day": 22, "packages": [{"package": "libz", "version": "1.0.0"}],
        }), 200)
        reopen = {e["advisory_id"]: e for e in assert_status(self.client.request("GET", "/exposures", token="tok-ops"), 200)["exposures"]}
        assert_eq(reopen["S90"]["opened_day"], 22, "reopened opened_day")
        assert_eq(reopen["S90"]["fix_by"], 29, "reopened fix_by")
        assert_eq(reopen["S90"]["overdue"], False, "reopened not overdue")

    def _chk_exposures_pagination(self) -> None:
        self.reset()
        assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": "1.0.0", "day": 0}), 201)
        for aid in ("A3", "A1", "A2"):
            assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
                "advisory_id": aid, "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
                "severity": 50, "likelihood": 10, "day": 0,
            }), 201)
        for dep in ("d3", "d1", "d2"):
            assert_status(self.client.request("POST", f"/deployments/{dep}/scans", token="tok-scanner", idempotency_key=new_key(), body={
                "day": 0, "packages": [{"package": "libz", "version": "1.0.0"}],
            }), 200)

        # Full ops order: d1/A1..d1/A3, d2/A1..d2/A3, d3/A1..d3/A3
        expected = [f"d{i}/A{j}" for i in (1, 2, 3) for j in (1, 2, 3)]
        got: list[str] = []
        after = None
        while True:
            params: dict[str, Any] = {"limit": 2}
            if after:
                params["after"] = after
            page = assert_status(self.client.request("GET", "/exposures", token="tok-ops", params=params), 200)
            keys = [f"{e['deployment_id']}/{e['advisory_id']}" for e in page["exposures"]]
            got.extend(keys)
            if not page["has_more"]:
                break
            after = keys[-1]
        assert_eq(got, expected, "paginated order")

        # Exact boundary: 6 exposures for t1 (d1, d3), limit=6 -> has_more False
        t1_page = assert_status(self.client.request("GET", "/exposures", token="tok-t1", params={"limit": 6}), 200)
        assert_eq(len(t1_page["exposures"]), 6, "team t1 sees only d1 and d3")
        assert_eq(t1_page["has_more"], False, "exact limit boundary has_more=False")

        # Invalid query params
        for bad_params in [
            {"limit": 0}, {"limit": 501}, {"limit": -1}, {"limit": "abc"},
            {"after": "no-slash"}, {"after": "a/b/c"}, {"after": "/A1"}, {"after": "d1/"},
            {"after": "bad$/A1"},
        ]:
            r = self.client.request("GET", "/exposures", token="tok-ops", params=bad_params)
            assert_error(r, 422, "validation_failed", f"bad exposures params {bad_params}")

        assert_error(self.client.request("GET", "/exposures", token="tok-ops", params={"deployment_id": "NOPE"}), 404, "not_found")
        assert_eq(len(assert_status(self.client.request("GET", "/exposures", token="tok-t1", params={"deployment_id": "d3"}), 200)["exposures"]), 3)

    def _chk_plans(self) -> None:
        self.reset()
        # Releases: libz 1.0.0, 1.1.0, 1.2.0, 2.0.0; libq 1.0.0 (no newer fix)
        for p, v in [("libz", "1.0.0"), ("libz", "1.1.0"), ("libz", "1.2.0"), ("libz", "2.0.0"), ("libq", "1.0.0")]:
            assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": p, "version": v, "day": 0}), 201)
        # Multi-range advisory: [1.0.0, 1.1.0) and [1.1.0, 1.2.0) -> 1.1.0 does NOT close it; 1.2.0 and 2.0.0 do
        assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
            "advisory_id": "A-MR", "package": "libz",
            "ranges": [{"introduced": "1.0.0", "fixed": "1.1.0"}, {"introduced": "1.1.0", "fixed": "1.2.0"}],
            "severity": 80, "likelihood": 100, "day": 0,
        }), 201)
        # Second advisory on libz covering [1.0.0, 1.2.0) (same package, test rule 3 one upgrade per dep+pkg)
        assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
            "advisory_id": "A-Z2", "package": "libz",
            "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
            "severity": 40, "likelihood": 10, "day": 0,
        }), 201)
        # Unfixable advisory on libq (no newer release)
        assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
            "advisory_id": "A-UNFIX", "package": "libq",
            "ranges": [{"introduced": "1.0.0", "fixed": None}],
            "severity": 99, "likelihood": 500, "day": 0,
        }), 201)
        # d1 window=[0], d2 window=[0,3], d3 window=[0..6]
        for d in ("d1", "d2", "d3"):
            assert_status(self.client.request("POST", f"/deployments/{d}/scans", token="tok-scanner", idempotency_key=new_key(), body={
                "day": 0, "packages": [{"package": "libz", "version": "1.0.0"}, {"package": "libq", "version": "1.0.0"}],
            }), 200)

        # Invalid slots
        for bad_slots in [-1, 1001, 1.5, True]:
            assert_error(self.client.request("POST", "/plans", token="tok-ops", idempotency_key=new_key(), body={"day": 0, "slots": bad_slots}), 422, "validation_failed")

        # Day 0: slots=0 -> empty plan
        p0 = assert_status(self.client.request("POST", "/plans", token="tok-ops", idempotency_key="pl0", body={"day": 0, "slots": 0}), 201)["plan"]
        assert_eq(p0, {"day": 0, "slots": 0, "upgrades": []}, "slots=0")
        # Duplicate plan same day -> 409 already_planned
        assert_error(self.client.request("POST", "/plans", token="tok-ops", idempotency_key="pl0-dup", body={"day": 0, "slots": 5}), 409, "already_planned")

        # Day 3: only d2 and d3 are in window (d1 window=[0] only). Ask for slots=10.
        # Only d2/libz and d3/libz can close an exposure (2 upgrades total; libq unfixable).
        p3 = assert_status(self.client.request("POST", "/plans", token="tok-ops", idempotency_key="pl3", body={"day": 3, "slots": 10}), 201)["plan"]
        assert_eq(p3["day"], 3)
        assert_eq(p3["slots"], 10)
        ups = p3["upgrades"]
        assert_eq(len(ups), 2, "must make exactly 2 upgrades (d2/libz and d3/libz)")
        pairs = {(u["deployment_id"], u["package"]) for u in ups}
        assert_eq(pairs, {("d2", "libz"), ("d3", "libz")}, "only windowed deployments with fixable pkg")
        for u in ups:
            assert_true(u["version"] in ("1.2.0", "2.0.0"), f"upgrade must close A-MR or A-Z2: {u}")

        # Rule 1: plan did NOT change what deployments run!
        d2 = assert_status(self.client.request("GET", "/deployments/d2", token="tok-ops"), 200)["deployment"]
        assert_eq(d2["packages"], [{"package": "libq", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}], "plan must not mutate running packages")

        # Day 10 (= 3 mod 7): test window wrap-around with slots=1
        p10 = assert_status(self.client.request("POST", "/plans", token="tok-ops", idempotency_key="pl10", body={"day": 10, "slots": 1}), 201)["plan"]
        assert_eq(len(p10["upgrades"]), 1, "slots=1 returns 1 upgrade")
        assert_true(p10["upgrades"][0]["deployment_id"] in ("d2", "d3"), "day 10 mod 7 == 3")

    def _chk_summary_risk(self) -> None:
        self.reset()
        assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": "1.0.0", "day": 0}), 201)
        assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
            "advisory_id": "A1", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
            "severity": 90, "likelihood": 100, "day": 0,
        }), 201)
        assert_status(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key=new_key(), body={
            "day": 0, "packages": [{"package": "libz", "version": "1.0.0"}],
        }), 200)
        # Day 0: crit=3, sev=90 -> 270
        s0 = assert_status(self.client.request("GET", "/summary", token="tok-ops"), 200)
        assert_eq(s0, {"day": 0, "open_exposures": 1, "overdue": 0, "exploited_open": 0, "risk": 270})

        # Flag exploited on day 3: crit=3, sev=90, exp=10 -> 2700
        assert_status(self.client.request("POST", "/advisories/A1/exploited", token="tok-feed", idempotency_key=new_key(), body={"day": 3}), 200)
        s3 = assert_status(self.client.request("GET", "/summary", token="tok-ops"), 200)
        assert_eq(s3, {"day": 3, "open_exposures": 1, "overdue": 0, "exploited_open": 1, "risk": 2700})

        # Change criticality 3->5 on day 7 (=fix_by): NOT overdue yet -> 5*90*10 = 4500
        assert_status(self.client.request("POST", "/deployments/d1/changes", token="tok-ops", idempotency_key=new_key(), body={"day": 7, "criticality": 5}), 200)
        s7 = assert_status(self.client.request("GET", "/summary", token="tok-ops"), 200)
        assert_eq(s7, {"day": 7, "open_exposures": 1, "overdue": 0, "exploited_open": 1, "risk": 4500})

        # Advance to day 8 (>fix_by=7): overdue -> 5*90*10*5 = 22500
        assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": "2.0.0", "day": 8}), 201)
        s8 = assert_status(self.client.request("GET", "/summary", token="tok-ops"), 200)
        assert_eq(s8, {"day": 8, "open_exposures": 1, "overdue": 1, "exploited_open": 1, "risk": 22500})

    def _chk_idempotency(self) -> None:
        self.reset()
        # Length boundaries: 0 and 201 -> 422; 1 and 200 -> 201
        for bad_key in ["", "x" * 201]:
            r = self.client.request("POST", "/releases", token="tok-feed", idempotency_key=bad_key, body={"package": "libz", "version": "1.0.0", "day": 0})
            assert_error(r, 422, "validation_failed", f"bad key len {len(bad_key)}")
        # Missing key on all 7 mutating endpoints
        for tok, path, body in [
            ("tok-feed", "/releases", {"package": "libz", "version": "1.0.0", "day": 0}),
            ("tok-feed", "/advisories", {"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": None, "fixed": None}], "severity": 10, "likelihood": 10, "day": 0}),
            ("tok-feed", "/advisories/A1/exploited", {"day": 0}),
            ("tok-scanner", "/deployments/d1/scans", {"day": 0, "packages": []}),
            ("tok-ops", "/deployments/d1/changes", {"day": 0, "criticality": 2}),
            ("tok-ops", "/tokens", {"role": "feed", "token": "f2", "day": 0}),
            ("tok-ops", "/plans", {"day": 0, "slots": 1}),
        ]:
            if path == "/advisories/A1/exploited":
                assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key="id-seed", body={"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": None, "fixed": None}], "severity": 10, "likelihood": 10, "day": 0}), 201)
            r = self.client.request("POST", path, token=tok, body=body)
            assert_error(r, 422, "validation_failed", f"missing key {path}")

        assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key="a", body={"package": "libz", "version": "1.0.0", "day": 0}), 201)
        assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key="b" * 200, body={"package": "libz", "version": "2.0.0", "day": 0}), 201)

        # Same key across different callers does not conflict
        assert_status(self.client.request("POST", "/plans", token="tok-ops", idempotency_key="a", body={"day": 0, "slots": 0}), 201)

        # Same key, same path, different body -> 409 idempotency_key_reuse
        assert_error(self.client.request("POST", "/releases", token="tok-feed", idempotency_key="a", body={
            "package": "libz", "version": "9.9.9", "day": 0,
        }), 409, "idempotency_key_reuse", "same key same path different body")

        # Different path with same key -> 409 idempotency_key_reuse
        assert_error(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key="a", body={
            "advisory_id": "A2", "package": "libz", "ranges": [{"introduced": None, "fixed": None}],
            "severity": 10, "likelihood": 10, "day": 0,
        }), 409, "idempotency_key_reuse", "same key different path")

        # Same key, different JSON key order, same object -> replay succeeds
        r_order = self.client.request("POST", "/releases", token="tok-feed", idempotency_key="a", raw_body='{"day":0,"version":"1.0.0","package":"libz"}')
        assert_status(r_order, 201, "same JSON object different key order")

        # Replay of a refusal (409 already_released)
        ref1 = self.client.request("POST", "/releases", token="tok-feed", idempotency_key="ref-k", body={"package": "libz", "version": "1.0.0", "day": 5})
        assert_error(ref1, 409, "already_released", "first refusal")
        # Advance day to 10 (failed refusal did not advance day, so use valid release)
        assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key="adv10", body={"package": "libz", "version": "3.0.0", "day": 10}), 201)
        ref2 = self.client.request("POST", "/releases", token="tok-feed", idempotency_key="ref-k", body={"package": "libz", "version": "1.0.0", "day": 5})
        assert_error(ref2, 409, "already_released", "replayed refusal before stale_time")
        assert_eq(ref2.json(), ref1.json(), "replayed refusal body matches exactly")

    def _chk_export_import(self) -> None:
        self.reset()
        # Build rich state
        assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key="ex-r1", body={"package": "libz", "version": "1.0.0", "day": 1}), 201)
        assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key="ex-r2", body={"package": "libz", "version": "2.0.0", "day": 1}), 201)
        assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key="ex-a1", body={
            "advisory_id": "A1", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
            "severity": 80, "likelihood": 100, "day": 2,
        }), 201)
        assert_status(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key="ex-s1", body={
            "day": 3, "packages": [{"package": "libz", "version": "1.0.0"}],
        }), 200)
        assert_status(self.client.request("POST", "/advisories/A1/exploited", token="tok-feed", idempotency_key="ex-e1", body={"day": 4}), 200)
        assert_status(self.client.request("POST", "/deployments/d1/changes", token="tok-ops", idempotency_key="ex-c1", body={"day": 5, "criticality": 4}), 200)
        assert_status(self.client.request("POST", "/plans", token="tok-ops", idempotency_key="ex-p1", body={"day": 7, "slots": 1}), 201)
        assert_status(self.client.request("POST", "/tokens", token="tok-ops", idempotency_key="ex-t1", body={"role": "feed", "token": "feed-imp", "day": 8}), 200)
        # Cached refusal on feed
        ref = self.client.request("POST", "/releases", token="feed-imp", idempotency_key="ex-ref", body={"package": "libz", "version": "1.0.0", "day": 8})
        assert_error(ref, 409, "already_released")

        exp = assert_status(self.client.request("GET", "/_test/export", timeout=RESET_LIMIT_S), 200, "export")
        sum_before = assert_status(self.client.request("GET", "/summary", token="tok-ops"), 200)
        ex_before = assert_status(self.client.request("GET", "/exposures", token="tok-ops"), 200)

        # Wipe via reset, then import
        self.reset()
        imp = self.client.request("POST", "/_test/import", body=exp, timeout=RESET_LIMIT_S)
        assert_eq(imp.status, 204, "import valid export")

        assert_eq(assert_status(self.client.request("GET", "/summary", token="tok-ops"), 200), sum_before, "summary after import")
        assert_eq(assert_status(self.client.request("GET", "/exposures", token="tok-ops"), 200), ex_before, "exposures after import")
        assert_error(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": "3.0.0", "day": 8}), 401, "unauthenticated", "old token stays invalid after import")
        assert_error(self.client.request("POST", "/tokens", token="tok-ops", idempotency_key=new_key(), body={"role": "scanner", "token": "tok-feed", "day": 8}), 409, "token_taken", "old token stays taken after import")
        assert_error(self.client.request("POST", "/releases", token="feed-imp", idempotency_key="ex-r1", body={"package": "libz", "version": "9.9.9", "day": 1}), 409, "idempotency_key_reuse", "pre-rotation key preserved across import")
        rep_ref = self.client.request("POST", "/releases", token="feed-imp", idempotency_key="ex-ref", body={"package": "libz", "version": "1.0.0", "day": 8})
        assert_error(rep_ref, 409, "already_released", "cached refusal preserved across import")
        assert_error(self.client.request("POST", "/plans", token="tok-ops", idempotency_key=new_key(), body={"day": 7, "slots": 1}), 409, "stale_time", "day preserved after import")
        assert_status(self.client.request("POST", "/plans", token="tok-ops", idempotency_key=new_key(), body={"day": 8, "slots": 1}), 201)
        assert_error(self.client.request("POST", "/plans", token="tok-ops", idempotency_key=new_key(), body={"day": 8, "slots": 1}), 409, "already_planned", "plan preserved after import")

        # Invalid import must fail 422 and change nothing
        for bad_imp in [{}, {"bogus": True}, "not-an-object", [1, 2, 3]]:
            r = self.client.request("POST", "/_test/import", body=bad_imp, timeout=RESET_LIMIT_S)
            assert_error(r, 422, "validation_failed", f"invalid import {bad_imp!r}")
        assert_eq(assert_status(self.client.request("GET", "/summary", token="tok-ops"), 200), sum_before, "state unchanged after invalid import")

    # ------------------------------------------------------------------
    # Concurrency checks (50 in flight)
    # ------------------------------------------------------------------
    def run_concurrency(self) -> None:
        self.run_check("concurrency_50_idempotent_race", ["S1-007", "S1-059"], self._chk_conc_race)
        self.run_check("concurrency_50_mixed_rw", ["S1-007", "S1-008"], self._chk_conc_mixed)

    def _chk_conc_race(self) -> None:
        self.reset()
        body = {"package": "libz", "version": "1.0.0", "day": 1}

        def send_one(_i: int) -> HttpResponse:
            return self.client.request("POST", "/releases", token="tok-feed", idempotency_key="race-key", body=body, timeout=REQUEST_LIMIT_S)

        with concurrent.futures.ThreadPoolExecutor(max_workers=50) as ex:
            resps = list(ex.map(send_one, range(50)))
        for r in resps:
            assert_true(r.status == 201, f"race status {r.status} body={r.body_text[:200]!r}")
            assert_true(r.elapsed_s <= REQUEST_LIMIT_S, f"race request took {r.elapsed_s:.3f}s > 1s")
        bodies = {r.body_text for r in resps}
        assert_eq(len(bodies), 1, "all 50 concurrent retries return identical body")

    def _chk_conc_mixed(self) -> None:
        self.reset()
        for i in range(5):
            assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": f"lib{i}", "version": "1.0.0", "day": 0}), 201)
            assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key=new_key(), body={
                "advisory_id": f"A{i}", "package": f"lib{i}", "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
                "severity": 50 + i * 10, "likelihood": 100, "day": 0,
            }), 201)

        def worker(i: int) -> HttpResponse:
            if i % 5 == 0:
                return self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": f"lib{i % 5}", "version": f"2.{i}.0", "day": 1}, timeout=REQUEST_LIMIT_S)
            if i % 5 == 1:
                return self.client.request("POST", f"/deployments/d{(i % 3) + 1}/scans", token="tok-scanner", idempotency_key=new_key(), body={"day": 1, "packages": [{"package": "lib0", "version": "1.0.0"}]}, timeout=REQUEST_LIMIT_S)
            if i % 5 == 2:
                return self.client.request("GET", "/exposures", token="tok-ops", timeout=REQUEST_LIMIT_S)
            if i % 5 == 3:
                return self.client.request("GET", "/summary", token="tok-ops", timeout=REQUEST_LIMIT_S)
            return self.client.request("GET", f"/deployments/d{(i % 3) + 1}", token="tok-ops", timeout=REQUEST_LIMIT_S)

        with concurrent.futures.ThreadPoolExecutor(max_workers=50) as ex:
            resps = list(ex.map(worker, range(50)))
        for idx, r in enumerate(resps):
            assert_true(r.status < 500, f"worker {idx} got 5xx: {r.status} {r.body_text[:200]}")
            assert_true(r.status in (200, 201), f"worker {idx} unexpected status {r.status}: {r.body_text[:200]}")
            assert_true(r.elapsed_s <= REQUEST_LIMIT_S, f"worker {idx} slow: {r.elapsed_s:.3f}s")

    # ------------------------------------------------------------------
    # Full-volume 180-day simulation & timing benchmark (§2, §11)
    # ------------------------------------------------------------------
    def run_volume(self, seed: int = 20261221) -> dict[str, Any]:
        summary: dict[str, Any] = {}

        def _vol() -> None:
            nonlocal summary
            rng = random.Random(seed)
            n_teams, n_deps, n_pkgs, n_advs, n_days = 20, 300, 100, 600, 180
            team_ids = [f"t{i + 1:02d}" for i in range(n_teams)]
            team_tokens = {t: f"tok-{t}-{seed}" for t in team_ids}
            deployments = []
            for i in range(n_deps):
                k = rng.choice([1, 2, 7])
                wins = list(range(7)) if k == 7 else sorted(rng.sample(range(7), k))
                deployments.append({
                    "deployment_id": f"d{i + 1:03d}",
                    "team_id": rng.choice(team_ids),
                    "criticality": rng.randint(1, 5),
                    "windows": wins,
                })
            reset_body = {
                "teams": [{"team_id": t, "token": team_tokens[t]} for t in team_ids],
                "deployments": deployments,
                "feed_token": f"feed-{seed}",
                "scanner_token": f"scan-{seed}",
                "ops_token": f"ops-{seed}",
            }
            self.reset(reset_body)
            feed_tok, scan_tok, ops_tok = reset_body["feed_token"], reset_body["scanner_token"], reset_body["ops_token"]

            pkgs = [f"lib{i + 1:03d}" for i in range(n_pkgs)]
            dep_map = {d["deployment_id"]: dict(d) for d in deployments}
            history: dict[str, list[str]] = {p: ["1.0.0"] for p in pkgs}
            releases_set: dict[str, set[str]] = {}
            advisories: dict[str, dict[str, Any]] = {}
            by_pkg: dict[str, list[str]] = {}
            reported: dict[str, dict[str, str]] = {d["deployment_id"]: {} for d in deployments}
            open_exp: dict[tuple[str, str], dict[str, Any]] = {}
            total_releases = 0
            per_ep: dict[str, list[float]] = {}
            slowest = {"elapsed_s": 0.0, "endpoint": "", "day": -1, "status": 0}
            over_half: list[dict[str, Any]] = []
            over_limit: list[dict[str, Any]] = []

            def timed(label: str, method: str, path: str, day: int, **kw: Any) -> HttpResponse:
                r = self.client.request(method, path, timeout=REQUEST_LIMIT_S, **kw)
                per_ep.setdefault(label, []).append(r.elapsed_s)
                if r.elapsed_s > slowest["elapsed_s"]:
                    slowest.update(elapsed_s=r.elapsed_s, endpoint=label, day=day, status=r.status)
                if r.elapsed_s > HALF_LIMIT_S:
                    over_half.append({"endpoint": label, "day": day, "elapsed_s": round(r.elapsed_s, 4), "status": r.status})
                if r.elapsed_s > REQUEST_LIMIT_S:
                    over_limit.append({"endpoint": label, "day": day, "elapsed_s": round(r.elapsed_s, 4), "status": r.status})
                return r

            # Pre-generate initial installs (up to 30 pkgs/deployment) and advisory schedule
            adv_days = sorted(rng.randrange(n_days) for _ in range(n_advs))
            adv_idx = 0
            key_bytes = str(seed).encode()
            exploit_sched: dict[int, list[str]] = {}

            def sync_exposures(dep_id: str, day: int) -> None:
                run = reported[dep_id]
                for aid in [a for (d, a) in open_exp if d == dep_id]:
                    adv = advisories[aid]
                    p = adv["package"]
                    if p not in run or not version_in_ranges(run[p], adv["ranges"]):
                        del open_exp[(dep_id, aid)]
                for p, ver in run.items():
                    for aid in by_pkg.get(p, ()):
                        if version_in_ranges(ver, advisories[aid]["ranges"]):
                            key = (dep_id, aid)
                            if key in open_exp:
                                open_exp[key]["version"] = ver
                            else:
                                open_exp[key] = {
                                    "package": p,
                                    "version": ver,
                                    "opened_day": day,
                                    "fix_by": fix_by_day(day, advisories[aid]["severity"]),
                                }

            # Release initial 1.0.0 and 1.1.0 for every package on day 0
            for p in pkgs:
                for v in ("1.0.0", "1.1.0", "1.2.0"):
                    r = timed("POST /releases", "POST", "/releases", 0, token=feed_tok, idempotency_key=new_key(), body={"package": p, "version": v, "day": 0})
                    assert_status(r, 201, f"vol init release {p} {v}")
                    releases_set.setdefault(p, set()).add(v)
                    if v not in history[p]:
                        history[p].append(v)
                    total_releases += 1

            # Initial scans: 20-30 packages per deployment
            for d in deployments:
                k = rng.randint(20, 30)
                chosen = rng.sample(pkgs, k)
                running = {p: "1.0.0" for p in sorted(chosen)}
                r = timed(
                    "POST /deployments/{id}/scans", "POST", f"/deployments/{d['deployment_id']}/scans", 0,
                    token=scan_tok, idempotency_key=new_key(),
                    body={"day": 0, "packages": [{"package": p, "version": v} for p, v in sorted(running.items())]},
                )
                assert_status(r, 200, f"vol init scan {d['deployment_id']}")
                reported[d["deployment_id"]] = running

            loss = 0
            for day in range(n_days):
                # Releases (cap total releases at 3000)
                if day > 0:
                    for _ in range(rng.randint(12, 18)):
                        if total_releases >= 3000:
                            break
                        p = rng.choice(pkgs)
                        maj, mn, pt = parse_version(history[p][-1])
                        roll = rng.random()
                        nv = f"{maj + 1}.0.0" if roll < 0.05 else (f"{maj}.{mn + 1}.0" if roll < 0.30 else f"{maj}.{mn}.{pt + 1}")
                        if nv in releases_set[p]:
                            continue
                        r = timed("POST /releases", "POST", "/releases", day, token=feed_tok, idempotency_key=new_key(), body={"package": p, "version": nv, "day": day})
                        assert_status(r, 201)
                        releases_set[p].add(nv)
                        history[p].append(nv)
                        total_releases += 1

                # Advisories
                while adv_idx < n_advs and adv_days[adv_idx] == day:
                    adv_idx += 1
                    aid = f"A{adv_idx:04d}"
                    p = rng.choice(pkgs)
                    hist = history[p]
                    intro = hist[0]
                    fixed = hist[-1] if len(hist) > 1 and parse_version(hist[-1]) > parse_version(intro) else None
                    sev = rng.choice([rng.randint(90, 100), rng.randint(70, 89), rng.randint(40, 69), rng.randint(5, 39)])
                    lik = rng.randint(1, 200)
                    adv_body = {
                        "advisory_id": aid, "package": p,
                        "ranges": [{"introduced": intro, "fixed": fixed}],
                        "severity": sev, "likelihood": lik, "day": day,
                    }
                    r = timed("POST /advisories", "POST", "/advisories", day, token=feed_tok, idempotency_key=new_key(), body=adv_body)
                    assert_status(r, 201)
                    advisories[aid] = {**adv_body, "exploited_day": None}
                    by_pkg.setdefault(p, []).append(aid)
                    for did in reported:
                        if p in reported[did]:
                            sync_exposures(did, day)
                    dg = hmac.new(key_bytes, aid.encode(), hashlib.sha256).digest()
                    u1, u2 = int.from_bytes(dg[:8], "big") / 2**64, int.from_bytes(dg[8:16], "big") / 2**64
                    if u1 < lik / 1000.0:
                        ed = day + 1 + math.floor(-math.log(1.0 - u2) * 10)
                        if ed < n_days:
                            exploit_sched.setdefault(ed, []).append(aid)

                # Exploits
                for aid in exploit_sched.get(day, ()):
                    r = timed("POST /advisories/{id}/exploited", "POST", f"/advisories/{aid}/exploited", day, token=feed_tok, idempotency_key=new_key(), body={"day": day})
                    assert_status(r, 200)
                    advisories[aid]["exploited_day"] = day

                # Occasional deployment change
                if day > 0 and day % 15 == 0:
                    d = rng.choice(deployments)
                    did = d["deployment_id"]
                    nc = rng.randint(1, 5)
                    r = timed("POST /deployments/{id}/changes", "POST", f"/deployments/{did}/changes", day, token=ops_tok, idempotency_key=new_key(), body={"day": day, "criticality": nc})
                    assert_status(r, 200)
                    dep_map[did]["criticality"] = nc

                # Plan
                slots = 36 if day % 7 < 5 else 12
                pr = timed("POST /plans", "POST", "/plans", day, token=ops_tok, idempotency_key=new_key(), body={"day": day, "slots": slots})
                plan = assert_status(pr, 201)["plan"]
                assert_true(len(plan["upgrades"]) <= slots, f"day {day}: upgrades > slots")
                seen_pairs: set[tuple[str, str]] = set()
                changed_deps: set[str] = set()
                for u in plan["upgrades"]:
                    did, p, tv = u["deployment_id"], u["package"], u["version"]
                    assert_true(day % 7 in dep_map[did]["windows"], f"day {day}: {did} outside window")
                    assert_true(p in reported[did], f"day {day}: {did} does not run {p}")
                    assert_true(tv in releases_set.get(p, ()), f"day {day}: unreleased {p} {tv}")
                    assert_true(parse_version(tv) > parse_version(reported[did][p]), f"day {day}: not newer")
                    assert_true((did, p) not in seen_pairs, f"day {day}: duplicate pair")
                    seen_pairs.add((did, p))
                # Rule 4 check before mutating reported[]
                if len(plan["upgrades"]) < slots:
                    for (did, aid), e in open_exp.items():
                        p = e["package"]
                        if (did, p) in seen_pairs or (day % 7) not in dep_map[did]["windows"]:
                            continue
                        cur = parse_version(reported[did][p])
                        rngs = advisories[aid]["ranges"]
                        closer = any(
                            parse_version(v) > cur and not version_in_ranges(v, rngs)
                            for v in releases_set.get(p, ())
                        )
                        if closer:
                            raise AssertionError(
                                f"day {day}: plan used {len(plan['upgrades'])}/{slots} slots while {did}/{p} could close {aid}"
                            )
                for u in plan["upgrades"]:
                    did, p, tv = u["deployment_id"], u["package"], u["version"]
                    reported[did][p] = tv
                    changed_deps.add(did)

                # Apply planned upgrades via scanner on same day
                for did in sorted(changed_deps):
                    r = timed(
                        "POST /deployments/{id}/scans", "POST", f"/deployments/{did}/scans", day,
                        token=scan_tok, idempotency_key=new_key(),
                        body={"day": day, "packages": [{"package": p, "version": v} for p, v in sorted(reported[did].items())]},
                    )
                    assert_status(r, 200)
                    sync_exposures(did, day)

                # Spot-check GET /summary, GET /exposures, GET /deployments/{id}, GET /advisories/{id}
                s = assert_status(timed("GET /summary", "GET", "/summary", day, token=ops_tok), 200)
                want_risk = sum(
                    exposure_weight(dep_map[d]["criticality"], advisories[a]["severity"], advisories[a]["exploited_day"], day, e["fix_by"])
                    for (d, a), e in open_exp.items()
                )
                want_overdue = sum(1 for e in open_exp.values() if day > e["fix_by"])
                want_exp = sum(1 for (_, a) in open_exp if advisories[a]["exploited_day"] is not None)
                assert_eq(s["day"], day, f"day {day} summary day")
                assert_eq(s["overdue"], want_overdue, f"day {day} summary overdue")
                assert_eq(s["exploited_open"], want_exp, f"day {day} summary exploited_open")
                assert_eq(s["risk"], want_risk, f"day {day} summary risk")
                assert_eq(s["open_exposures"], len(open_exp), f"day {day} open_exposures")
                loss += want_risk

                if day in (0, 60, 120, 179):
                    # Full paginated /exposures read
                    after = None
                    cnt = 0
                    while True:
                        params = {"limit": 500}
                        if after:
                            params["after"] = after
                        pg = assert_status(timed("GET /exposures", "GET", "/exposures", day, token=ops_tok, params=params), 200)
                        cnt += len(pg["exposures"])
                        if not pg["has_more"]:
                            break
                        last = pg["exposures"][-1]
                        after = f"{last['deployment_id']}/{last['advisory_id']}"
                    assert_eq(cnt, len(open_exp), f"day {day} paginated exposure count")
                    assert_status(timed("GET /deployments/{id}", "GET", "/deployments/d001", day, token=ops_tok), 200)
                    if advisories:
                        first_a = next(iter(advisories))
                        assert_status(timed("GET /advisories/{id}", "GET", f"/advisories/{first_a}", day, token=ops_tok), 200)

            ep_stats = {}
            for ep, vals in sorted(per_ep.items()):
                vals_s = sorted(vals)
                ep_stats[ep] = {
                    "count": len(vals_s),
                    "p50_ms": round(vals_s[len(vals_s) // 2] * 1000, 2),
                    "p95_ms": round(vals_s[int(len(vals_s) * 0.95)] * 1000, 2),
                    "max_ms": round(vals_s[-1] * 1000, 2),
                }
            summary = {
                "seed": seed,
                "loss": loss,
                "releases": total_releases,
                "advisories": len(advisories),
                "slowest": {**slowest, "elapsed_ms": round(slowest["elapsed_s"] * 1000, 2)},
                "over_half_limit_count": len(over_half),
                "over_limit_count": len(over_limit),
                "endpoints": ep_stats,
            }
            assert_true(
                not over_limit,
                f"{len(over_limit)} requests exceeded 1.0s limit; slowest={summary['slowest']}",
            )
            assert_true(
                not over_half,
                f"{len(over_half)} requests exceeded 0.5s (half of 1.0s limit); slowest={summary['slowest']}",
            )

        self.run_check("volume_180d_max_scale_and_timing", ["S1-006", "S1-008", "S1-057"], _vol)
        return summary

    # ------------------------------------------------------------------
    # Durability check across SIGKILL restart (§2, §12)
    # ------------------------------------------------------------------
    def run_durability(self) -> None:
        if not self.restart_cmd:
            self.results.append(CheckResult("durability_sigkill_restart", ["S1-006", "S1-063"], "SKIP", "no --restart-cmd provided"))
            return

        def _dur() -> None:
            self.reset()
            assert_status(self.client.request("POST", "/releases", token="tok-feed", idempotency_key="dur-r1", body={"package": "libz", "version": "1.0.0", "day": 1}), 201)
            assert_status(self.client.request("POST", "/advisories", token="tok-feed", idempotency_key="dur-a1", body={
                "advisory_id": "A1", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}],
                "severity": 80, "likelihood": 100, "day": 2,
            }), 201)
            assert_status(self.client.request("POST", "/deployments/d1/scans", token="tok-scanner", idempotency_key="dur-s1", body={
                "day": 3, "packages": [{"package": "libz", "version": "1.0.0"}],
            }), 200)
            assert_status(self.client.request("POST", "/tokens", token="tok-ops", idempotency_key="dur-t1", body={"role": "feed", "token": "feed-dur", "day": 4}), 200)
            ref1 = self.client.request("POST", "/releases", token="feed-dur", idempotency_key="dur-ref", body={"package": "libz", "version": "1.0.0", "day": 4})
            assert_error(ref1, 409, "already_released")
            sum_before = assert_status(self.client.request("GET", "/summary", token="tok-ops"), 200)
            ex_before = assert_status(self.client.request("GET", "/exposures", token="tok-ops"), 200)

            proc = subprocess.run(self.restart_cmd, shell=True, capture_output=True, text=True, timeout=120, check=False)
            assert_true(proc.returncode == 0, f"restart command failed: {proc.stderr or proc.stdout}")
            boot_s = self.wait_healthy(HEALTH_LIMIT_S)
            assert_true(boot_s <= HEALTH_LIMIT_S, f"restart health took {boot_s:.2f}s")

            assert_eq(assert_status(self.client.request("GET", "/summary", token="tok-ops"), 200), sum_before, "summary after SIGKILL")
            assert_eq(assert_status(self.client.request("GET", "/exposures", token="tok-ops"), 200), ex_before, "exposures after SIGKILL")
            assert_error(self.client.request("POST", "/releases", token="tok-feed", idempotency_key=new_key(), body={"package": "libz", "version": "9.0.0", "day": 4}), 401, "unauthenticated", "old token stays unknown after SIGKILL")
            assert_status(self.client.request("POST", "/releases", token="feed-dur", idempotency_key="dur-r1", body={"package": "libz", "version": "1.0.0", "day": 1}), 201, "idempotency replay after SIGKILL")
            ref2 = self.client.request("POST", "/releases", token="feed-dur", idempotency_key="dur-ref", body={"package": "libz", "version": "1.0.0", "day": 4})
            assert_error(ref2, 409, "already_released", "refusal replay after SIGKILL")
            assert_eq(ref2.json(), ref1.json())
            assert_error(self.client.request("POST", "/plans", token="tok-ops", idempotency_key=new_key(), body={"day": 3, "slots": 0}), 409, "stale_time", "day preserved after SIGKILL")

        self.run_check("durability_sigkill_restart", ["S1-006", "S1-063"], _dur)


def main() -> int:
    ap = argparse.ArgumentParser(description="Stage 1 Exposure verification suite")
    ap.add_argument("--base-url", required=True, help="e.g. http://127.0.0.1:19001")
    ap.add_argument("--mode", choices=("functional", "concurrency", "volume", "durability", "all"), default="functional")
    ap.add_argument("--out-dir", required=True, help="directory outside repo for raw JSON report")
    ap.add_argument("--seed", type=int, default=20261221)
    ap.add_argument("--restart-cmd", default=None, help="optional shell command that SIGKILL-restarts the service")
    args = ap.parse_args()

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    suite = Suite(HttpClient(args.base_url), restart_cmd=args.restart_cmd)
    vol_summary: dict[str, Any] = {}

    if args.mode in ("functional", "all"):
        suite.run_functional()
    if args.mode in ("concurrency", "all"):
        suite.run_concurrency()
    if args.mode in ("volume", "all"):
        vol_summary = suite.run_volume(seed=args.seed)
    if args.mode in ("durability", "all"):
        suite.run_durability()

    passed = sum(1 for r in suite.results if r.status == "PASS")
    failed = sum(1 for r in suite.results if r.status == "FAIL")
    skipped = sum(1 for r in suite.results if r.status == "SKIP")
    report = {
        "mode": args.mode,
        "base_url": args.base_url,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "volume": vol_summary,
        "checks": [r.__dict__ for r in suite.results],
    }
    out_file = out_dir / f"verify-stage1-{args.mode}.json"
    out_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"verify_stage1 ({args.mode}): {passed} passed, {failed} failed, {skipped} skipped -> {out_file}")
    for r in suite.results:
        if r.status == "FAIL":
            print(f"  FAIL {r.name} [{','.join(r.req_ids)}]: {r.detail}")
    if vol_summary:
        print(f"  volume loss={vol_summary['loss']} slowest={vol_summary['slowest']} over_0.5s={vol_summary['over_half_limit_count']} over_1.0s={vol_summary['over_limit_count']}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
