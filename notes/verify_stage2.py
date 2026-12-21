#!/usr/bin/env python3
"""Independent Stage 2 verification suite for the Exposure service (black-box).

Pure Python stdlib (no third-party dependencies). Covers all Stage 2 API parts:
- Ecosystems (plain, wren, heron, crane), isolation, ordering, filtering
- Ecosystem version validation, ordering, equivalence, and spelling preservation
- Shared slots for wren/heron/crane and per-upgrade slots for plain
- Yanked releases (POST /yanks) and idempotency/RBAC/check-order
- Freezes (POST /freezes) and idempotency/RBAC/check-order
- Stage 1 -> Stage 2 upgrade export/import compatibility (--previous-base-url)
- Stage 2 export/import equivalence
- 50-in-flight concurrency
- SIGKILL durability (--restart-cmd)
- 180-day max-volume simulation across all 4 ecosystems with timing gates

Usage:
  python3 notes/verify_stage2.py --base-url http://127.0.0.1:19402 --mode all \
    --previous-base-url http://127.0.0.1:19401 \
    --restart-cmd "docker restart --signal KILL r7-verifier-s2-svc" \
    --out-dir /mnt/c/df/r7/work/verify-s2-run1
"""
from __future__ import annotations

import argparse
import concurrent.futures
import http.client
import json
import os
import random
import re
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable


ECOSYSTEMS = ("plain", "wren", "heron", "crane")
LONGEST_VERSION = 64
_N = r"(?:0|[1-9][0-9]{0,8})"
_PLAIN_RE = re.compile(rf"({_N})\.({_N})\.({_N})")
_WREN_RE = re.compile(
    rf"({_N})\.({_N})\.({_N})"
    rf"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    rf"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
_HERON_RE = re.compile(
    rf"(?:({_N})!)?({_N}(?:\.{_N}){{0,4}})(?:(a|b|rc)({_N})|\.(post|dev)({_N}))?"
)
_CRANE_RE = re.compile(
    rf"(?:({_N}):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?"
)
_HERON_RANK = {"dev": 0, "a": 1, "b": 2, "rc": 3, None: 4, "post": 5}
_CRANE_END = ((0,), 0)
_BANDS = ((90, 7), (70, 30), (40, 90), (0, 180))

FEED_TOKEN = "s2-feed-tok"
SCANNER_TOKEN = "s2-scanner-tok"
OPS_TOKEN = "s2-ops-tok"
TEAM_TOKENS = {"t1": "s2-team-t1", "t2": "s2-team-t2"}


# --- Version ordering reference (spec Stage 2) ----------------------------------------

def _crane_weight(ch: str) -> int:
    if ch == "~":
        return -1
    if ch == ".":
        return 300
    if ch == "+":
        return 301
    return ord(ch)


def _crane_part(text: str) -> tuple:
    runs = []
    for letters, digits in re.findall(r"([^0-9]*)([0-9]*)", text):
        if letters or digits:
            runs.append((tuple(_crane_weight(c) for c in letters) + (0,), int(digits or "0")))
    runs.append(_CRANE_END)
    return tuple(runs)


def version_key(ecosystem: str, text: str) -> tuple:
    if not isinstance(text, str) or not text.isascii() or len(text) > LONGEST_VERSION:
        raise ValueError(f"invalid {ecosystem} version: {text!r}")
    if ecosystem == "plain":
        m = _PLAIN_RE.fullmatch(text)
        if not m:
            raise ValueError(f"invalid plain version: {text!r}")
        return tuple(int(g) for g in m.groups())
    if ecosystem == "wren":
        m = _WREN_RE.fullmatch(text)
        if not m:
            raise ValueError(f"invalid wren version: {text!r}")
        core = tuple(int(g) for g in m.groups()[:3])
        if m.group(4) is None:
            return (core, 1, ())
        ids = []
        for ident in m.group(4).split("."):
            if ident.isdigit():
                if not re.fullmatch(_N, ident):
                    raise ValueError(f"invalid numeric wren prerelease id: {ident!r}")
                ids.append((1, int(ident)))
            else:
                ids.append((0, ident))
        return (core, 0, tuple(ids))
    if ecosystem == "heron":
        m = _HERON_RE.fullmatch(text)
        if not m:
            raise ValueError(f"invalid heron version: {text!r}")
        epoch, rel, pre, pre_n, other, other_n = m.groups()
        nums = [int(n) for n in rel.split(".")]
        while nums and nums[-1] == 0:
            nums.pop()
        kind, n = (pre, pre_n) if pre else (other, other_n)
        return (int(epoch or "0"), tuple(nums), _HERON_RANK[kind], int(n or "0"))
    if ecosystem == "crane":
        m = _CRANE_RE.fullmatch(text)
        if not m or re.search(r"[0-9]{10}", text):
            raise ValueError(f"invalid crane version: {text!r}")
        epoch, upstream, revision = m.groups()
        return (int(epoch or "0"), _crane_part(upstream), _crane_part(revision or "0"))
    raise ValueError(f"unknown ecosystem: {ecosystem!r}")


def same_ver(eco: str, a: str, b: str) -> bool:
    return version_key(eco, a) == version_key(eco, b)


def in_ranges(eco: str, v: str, ranges: list[dict]) -> bool:
    at = version_key(eco, v)
    return any(
        (r["introduced"] is None or at >= version_key(eco, r["introduced"]))
        and (r["fixed"] is None or at < version_key(eco, r["fixed"]))
        for r in ranges
    )


def fix_by(opened_day: int, severity: int) -> int:
    for lo, delta in _BANDS:
        if severity >= lo:
            return opened_day + delta
    return opened_day + 180


def plan_slot_cost(upgrades: list[dict]) -> int:
    grouped = {
        (u["ecosystem"], u["package"], version_key(u["ecosystem"], u["version"]))
        for u in upgrades
        if u["ecosystem"] != "plain"
    }
    plain_count = sum(1 for u in upgrades if u["ecosystem"] == "plain")
    return len(grouped) + plain_count


# --- HTTP Client ----------------------------------------------------------------------

class KeyGen:
    def __init__(self, prefix: str = "s2") -> None:
        self._prefix = prefix
        self._n = 0

    def next(self) -> str:
        self._n += 1
        return f"{self._prefix}-{self._n}"


@dataclass
class Response:
    status: int
    body_text: str
    elapsed: float
    headers: dict[str, str] = field(default_factory=dict)

    def json(self) -> Any:
        return json.loads(self.body_text) if self.body_text else None


class Client:
    def __init__(self, base_url: str, keygen: KeyGen) -> None:
        self.base_url = base_url.rstrip("/")
        self.keygen = keygen
        self.timings: list[dict[str, Any]] = []
        self.record_timings = False

    def request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        json_body: Any = None,
        raw_body: bytes | None = None,
        headers: dict[str, str] | None = None,
        idem_key: str | None = None,
        auto_idem: bool = False,
        timeout: float = 1.0,
        timing_label: str | None = None,
    ) -> Response:
        url = self.base_url + path
        req_headers: dict[str, str] = {}
        if token is not None:
            req_headers["Authorization"] = f"Bearer {token}"
        data: bytes | None = raw_body
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            req_headers["Content-Type"] = "application/json"
        if idem_key is not None:
            req_headers["Idempotency-Key"] = idem_key
        elif auto_idem:
            req_headers["Idempotency-Key"] = self.keygen.next()
        if headers:
            req_headers.update(headers)
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                dt = time.perf_counter() - t0
                out = Response(resp.status, body, dt, {k.lower(): v for k, v in resp.headers.items()})
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            dt = time.perf_counter() - t0
            out = Response(exc.code, body, dt, {k.lower(): v for k, v in exc.headers.items()})
        except (TimeoutError, http.client.HTTPException, OSError) as exc:
            dt = time.perf_counter() - t0
            raise AssertionError(f"{method} {path} transport error after {dt*1000:.2f}ms: {exc}") from exc
        if self.record_timings and timing_label:
            self.timings.append({
                "label": timing_label,
                "method": method,
                "path": path,
                "status": out.status,
                "ms": round(dt * 1000.0, 3),
            })
        return out

    def get(self, path: str, token: str | None = None, **kw: Any) -> Response:
        return self.request("GET", path, token=token, **kw)

    def post(self, path: str, token: str | None = None, json_body: Any = None, **kw: Any) -> Response:
        return self.request("POST", path, token=token, json_body=json_body, **kw)

    def reset_small(self) -> None:
        body = {
            "teams": [
                {"team_id": "t1", "token": TEAM_TOKENS["t1"]},
                {"team_id": "t2", "token": TEAM_TOKENS["t2"]},
            ],
            "deployments": [
                {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
                {"deployment_id": "d2", "team_id": "t1", "criticality": 2, "windows": [0, 1, 2, 3, 4, 5, 6]},
                {"deployment_id": "d3", "team_id": "t2", "criticality": 4, "windows": [0, 2, 4]},
            ],
            "feed_token": FEED_TOKEN,
            "scanner_token": SCANNER_TOKEN,
            "ops_token": OPS_TOKEN,
        }
        assert_status(self.post("/_test/reset", json_body=body, timeout=10.0), 204)


def assert_status(resp: Response, want: int, msg: str = "") -> Response:
    if resp.status != want:
        raise AssertionError(
            f"expected HTTP {want}, got {resp.status}: {resp.body_text[:400]}"
            + (f" ({msg})" if msg else "")
        )
    return resp


def assert_error(resp: Response, status: int, code: str, msg: str = "") -> Response:
    assert_status(resp, status, msg)
    data = resp.json()
    if (
        not isinstance(data, dict)
        or "error" not in data
        or not isinstance(data["error"], dict)
        or data["error"].get("code") != code
        or not isinstance(data["error"].get("message"), str)
        or not data["error"]["message"]
    ):
        raise AssertionError(
            f"expected error envelope code={code!r}, got {resp.body_text[:400]}"
            + (f" ({msg})" if msg else "")
        )
    return resp


def wait_healthy(base_url: str, timeout_s: float = 60.0) -> None:
    deadline = time.monotonic() + timeout_s
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(base_url.rstrip("/") + "/health", timeout=3.0) as r:
                if r.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(0.25)
    raise AssertionError(f"service at {base_url} not healthy within {timeout_s}s: {last_err}")


# --- Functional checks ----------------------------------------------------------------

def check_ecosystems_isolation_and_ordering(c: Client) -> None:
    """Covers S2-001, S2-002, S2-003, S2-004, S2-006."""
    c.reset_small()

    # Unknown ecosystems -> 422 on release, advisory, scan
    for bad in ("pip", "npm", "cargo", "", "PLAIN", "Wren", 123, None):
        assert_error(
            c.post("/releases", FEED_TOKEN, {"ecosystem": bad, "package": "libz", "version": "1.0.0", "day": 0}, auto_idem=True),
            422, "validation_failed", f"bad release eco={bad!r}",
        )
        assert_error(
            c.post("/advisories", FEED_TOKEN, {
                "advisory_id": "BAD", "ecosystem": bad, "package": "libz",
                "ranges": [{"introduced": None, "fixed": "1.1.0"}],
                "severity": 50, "likelihood": 10, "day": 0,
            }, auto_idem=True),
            422, "validation_failed", f"bad advisory eco={bad!r}",
        )
        assert_error(
            c.post("/deployments/d1/scans", SCANNER_TOKEN, {
                "day": 0, "packages": [{"ecosystem": bad, "package": "libz", "version": "1.0.0"}],
            }, auto_idem=True),
            422, "validation_failed", f"bad scan eco={bad!r}",
        )

    # Release same name `libz` in all four ecosystems (omitting ecosystem -> plain)
    r_plain = assert_status(
        c.post("/releases", FEED_TOKEN, {"package": "libz", "version": "1.0.0", "day": 0}, auto_idem=True), 201
    ).json()["release"]
    assert r_plain == {"ecosystem": "plain", "package": "libz", "version": "1.0.0", "day": 0}
    assert_error(
        c.post("/releases", FEED_TOKEN, {"ecosystem": "plain", "package": "libz", "version": "1.0.0", "day": 0}, auto_idem=True),
        409, "already_released", "default plain == explicit plain",
    )
    for eco, ver in (("wren", "1.0.0"), ("heron", "1.0"), ("crane", "1.0-1")):
        rel = assert_status(
            c.post("/releases", FEED_TOKEN, {"ecosystem": eco, "package": "libz", "version": ver, "day": 0}, auto_idem=True), 201
        ).json()["release"]
        assert rel == {"ecosystem": eco, "package": "libz", "version": ver, "day": 0}

    # Extra package `alpha` in wren to verify ordering: (ecosystem, package)
    assert_status(
        c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": "alpha", "version": "0.1.0", "day": 0}, auto_idem=True), 201
    )

    # Duplicate (ecosystem, package) in scan -> 422; same name in different ecosystems -> OK
    assert_error(
        c.post("/deployments/d1/scans", SCANNER_TOKEN, {
            "day": 0,
            "packages": [
                {"package": "libz", "version": "1.0.0"},
                {"ecosystem": "plain", "package": "libz", "version": "1.0.0"},
            ],
        }, auto_idem=True),
        422, "validation_failed", "implicit plain + explicit plain duplicate",
    )

    # Advisory in wren libz must NOT expose plain/heron/crane libz
    adv = assert_status(
        c.post("/advisories", FEED_TOKEN, {
            "advisory_id": "A-WREN", "ecosystem": "wren", "package": "libz",
            "ranges": [{"introduced": None, "fixed": "2.0.0"}],
            "severity": 60, "likelihood": 100, "day": 0,
        }, auto_idem=True), 201
    ).json()["advisory"]
    assert adv["ecosystem"] == "wren" and adv["package"] == "libz"

    # Default ecosystem advisory -> plain
    adv_p = assert_status(
        c.post("/advisories", FEED_TOKEN, {
            "advisory_id": "A-PLAIN", "package": "libz",
            "ranges": [{"introduced": None, "fixed": "2.0.0"}],
            "severity": 40, "likelihood": 100, "day": 0,
        }, auto_idem=True), 201
    ).json()["advisory"]
    assert adv_p["ecosystem"] == "plain"

    # Scan in shuffled order -> deployment.packages must be sorted by (ecosystem, package)
    scan_res = assert_status(
        c.post("/deployments/d1/scans", SCANNER_TOKEN, {
            "day": 0,
            "packages": [
                {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
                {"package": "libz", "version": "1.0.0"},
                {"ecosystem": "heron", "package": "libz", "version": "1.0"},
                {"ecosystem": "wren", "package": "alpha", "version": "0.1.0"},
                {"ecosystem": "crane", "package": "libz", "version": "1.0-1"},
            ],
        }, auto_idem=True), 200
    ).json()["deployment"]
    want_pkgs = [
        {"ecosystem": "crane", "package": "libz", "version": "1.0-1"},
        {"ecosystem": "heron", "package": "libz", "version": "1.0"},
        {"ecosystem": "plain", "package": "libz", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "alpha", "version": "0.1.0"},
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
    ]
    assert scan_res["packages"] == want_pkgs, f"got {scan_res['packages']}"
    got_dep = assert_status(c.get("/deployments/d1", OPS_TOKEN), 200).json()["deployment"]
    assert got_dep["packages"] == want_pkgs

    # Exposures carry ecosystem
    exps = assert_status(c.get("/exposures", OPS_TOKEN), 200).json()["exposures"]
    assert [(e["advisory_id"], e["ecosystem"], e["package"]) for e in exps] == [
        ("A-PLAIN", "plain", "libz"),
        ("A-WREN", "wren", "libz"),
    ]

    # Plan upgrades carry ecosystem
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": "libz", "version": "2.0.0", "day": 0}, auto_idem=True), 201)
    plan = assert_status(c.post("/plans", OPS_TOKEN, {"day": 0, "slots": 5}, auto_idem=True), 201).json()["plan"]
    assert plan["upgrades"] == [{"deployment_id": "d1", "ecosystem": "wren", "package": "libz", "version": "2.0.0"}]

    # Unknown release in one ecosystem even though same name+version released in another
    assert_error(
        c.post("/deployments/d2/scans", SCANNER_TOKEN, {
            "day": 0, "packages": [{"ecosystem": "crane", "package": "libz", "version": "2.0.0"}],
        }, auto_idem=True),
        409, "unknown_release",
    )


def check_exposures_ecosystem_filter_and_pagination(c: Client) -> None:
    """Covers S2-005."""
    c.reset_small()
    for eco, v in (("plain", "1.0.0"), ("wren", "1.0.0"), ("heron", "1.0"), ("crane", "1.0-1")):
        assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": eco, "package": "p", "version": v, "day": 0}, auto_idem=True), 201)
        assert_status(c.post("/advisories", FEED_TOKEN, {
            "advisory_id": f"A-{eco}", "ecosystem": eco, "package": "p",
            "ranges": [{"introduced": None, "fixed": None}],
            "severity": 50, "likelihood": 100, "day": 0,
        }, auto_idem=True), 201)
    pkgs = [
        {"ecosystem": "plain", "package": "p", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "p", "version": "1.0.0"},
        {"ecosystem": "heron", "package": "p", "version": "1.0"},
        {"ecosystem": "crane", "package": "p", "version": "1.0-1"},
    ]
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 0, "packages": pkgs}, auto_idem=True), 200)
    assert_status(c.post("/deployments/d3/scans", SCANNER_TOKEN, {"day": 0, "packages": pkgs}, auto_idem=True), 200)

    for eco in ECOSYSTEMS:
        data = assert_status(c.get(f"/exposures?ecosystem={eco}", OPS_TOKEN), 200).json()
        assert [(e["deployment_id"], e["advisory_id"], e["ecosystem"]) for e in data["exposures"]] == [
            ("d1", f"A-{eco}", eco),
            ("d3", f"A-{eco}", eco),
        ]
        assert data["has_more"] is False

    # Combined ecosystem + deployment_id + team scoping + pagination
    p1 = assert_status(c.get("/exposures?ecosystem=heron&limit=1", OPS_TOKEN), 200).json()
    assert len(p1["exposures"]) == 1 and p1["has_more"] is True
    assert p1["exposures"][0]["deployment_id"] == "d1"
    p2 = assert_status(c.get("/exposures?ecosystem=heron&limit=1&after=d1/A-heron", OPS_TOKEN), 200).json()
    assert len(p2["exposures"]) == 1 and p2["has_more"] is False
    assert p2["exposures"][0]["deployment_id"] == "d3"

    t1 = assert_status(c.get("/exposures?ecosystem=crane", TEAM_TOKENS["t1"]), 200).json()
    assert [e["deployment_id"] for e in t1["exposures"]] == ["d1"]

    for bad in ("pip", "", "PLAIN", "unknown"):
        assert_error(c.get(f"/exposures?ecosystem={bad}", OPS_TOKEN), 422, "validation_failed", f"bad eco filter {bad!r}")


def check_version_validation_all_ecosystems(c: Client) -> None:
    """Covers S2-007, S2-010, S2-011, S2-012, S2-014, S2-016, S2-018."""
    c.reset_small()

    valid_cases = [
        ("plain", "0.0.0"),
        ("plain", "999999999.0.1"),
        ("wren", "1.4.0"),
        ("wren", "1.4.0-rc.2"),
        ("wren", "1.4.0+exp.7"),
        ("wren", "1.4.0-rc.2+exp.7"),
        ("wren", "1.0.0-0a"),        # alphanumeric allows leading 0
        ("wren", "1.0.0+01"),        # build metadata allows leading 0
        ("wren", "1.0.0-" + "a" * 58),  # total length == 64
        ("heron", "2"),
        ("heron", "2.0"),
        ("heron", "1.2.3.4.5"),
        ("heron", "1!0.3"),
        ("heron", "2.0a0"),
        ("heron", "2.0b12"),
        ("heron", "2.0rc1"),
        ("heron", "2.0.post3"),
        ("heron", "3.1.dev0"),
        ("heron", "0!1.0"),
        ("crane", "1"),
        ("crane", "1.2"),
        ("crane", "1.2-3"),
        ("crane", "001.002-003"),    # leading zeros allowed in crane
        ("crane", "2:0.9~rc1-1"),
        ("crane", "1.10+dfsg.1"),
        ("crane", "0:1.0-0"),
        ("crane", "1." + "a" * 62),  # total length == 64
    ]
    for idx, (eco, ver) in enumerate(valid_cases):
        assert len(ver) <= 64
        assert_status(
            c.post("/releases", FEED_TOKEN, {"ecosystem": eco, "package": f"v{idx}", "version": ver, "day": 0}, auto_idem=True),
            201, f"valid {eco} {ver!r}",
        )

    invalid_cases = [
        ("plain", "1.2"),
        ("plain", "01.2.3"),
        ("plain", "1.2.3-rc.1"),
        ("plain", "1000000000.0.0"),
        ("wren", "1.2"),
        ("wren", "01.2.3"),
        ("wren", "1.0.0-01"),        # numeric prerelease with leading zero
        ("wren", "1.0.0-1000000000"),  # numeric prerelease > 9 digits
        ("wren", "1.0.0-"),
        ("wren", "1.0.0+"),
        ("wren", "1.0.0-a..b"),
        ("wren", "1.0.0-a_b"),
        ("wren", "1.0.0-" + "a" * 59),  # length == 65
        ("wren", "1.0.0-\u00e9"),    # non-ASCII
        ("heron", "1.2.3.4.5.6"),    # 6 release components
        ("heron", "01!1.0"),         # leading zero in epoch
        ("heron", "1!01.0"),         # leading zero in release
        ("heron", "1.0alpha1"),      # invalid suffix
        ("heron", "1.0a1b2"),        # two suffixes
        ("heron", "1.0.dev0.post1"), # two suffixes
        ("heron", "1.0.post01"),     # leading zero in suffix number
        ("heron", "1.0-" + "1"),     # dash invalid
        ("heron", "1.0." + "0." * 30 + "1"),  # > 64 chars
        ("heron", "1.0+local"),
        ("crane", "a1.0"),           # upstream must start with digit
        ("crane", "01:1.0"),         # leading zero in epoch
        ("crane", "1:1.0-1-2"),      # two dashes (revision can't have '-')
        ("crane", "1.0-"),           # empty revision
        ("crane", "1234567890.0"),   # 10-digit run
        ("crane", "1.0_1"),          # '_' not allowed
        ("crane", "1." + "a" * 63),  # length == 65
        ("crane", "1.0-\u00e9"),     # non-ASCII
    ]
    for eco, ver in invalid_cases:
        assert_error(
            c.post("/releases", FEED_TOKEN, {"ecosystem": eco, "package": "bad", "version": ver, "day": 0}, auto_idem=True),
            422, "validation_failed", f"invalid {eco} {ver!r}",
        )

    # Advisory range bounds checked in advisory's ecosystem and introduced < fixed by version order
    assert_error(
        c.post("/advisories", FEED_TOKEN, {
            "advisory_id": "BAD-RNG-1", "ecosystem": "heron", "package": "x",
            "ranges": [{"introduced": "2.0", "fixed": "2.0.0"}],
            "severity": 50, "likelihood": 10, "day": 0,
        }, auto_idem=True),
        422, "validation_failed", "equal heron bounds",
    )
    assert_error(
        c.post("/advisories", FEED_TOKEN, {
            "advisory_id": "BAD-RNG-2", "ecosystem": "wren", "package": "x",
            "ranges": [{"introduced": "1.0.0+a", "fixed": "1.0.0+b"}],
            "severity": 50, "likelihood": 10, "day": 0,
        }, auto_idem=True),
        422, "validation_failed", "equal wren bounds ignoring build metadata",
    )
    assert_error(
        c.post("/advisories", FEED_TOKEN, {
            "advisory_id": "BAD-RNG-3", "ecosystem": "crane", "package": "x",
            "ranges": [{"introduced": "0:1.0-0", "fixed": "1.0"}],
            "severity": 50, "likelihood": 10, "day": 0,
        }, auto_idem=True),
        422, "validation_failed", "equal crane bounds",
    )
    assert_error(
        c.post("/advisories", FEED_TOKEN, {
            "advisory_id": "BAD-RNG-4", "ecosystem": "plain", "package": "x",
            "ranges": [{"introduced": "1.0", "fixed": None}],
            "severity": 50, "likelihood": 10, "day": 0,
        }, auto_idem=True),
        422, "validation_failed", "heron version in plain advisory",
    )


def check_version_ordering_all_ecosystems(c: Client) -> None:
    """Covers S2-011, S2-013, S2-015, S2-017."""
    c.reset_small()

    chains: dict[str, list[str]] = {
        "plain": ["0.0.0", "0.9.9", "0.10.0", "1.0.0", "1.9.0", "1.10.0", "2.0.0"],
        "wren": [
            "1.0.0-alpha",
            "1.0.0-alpha.beta",
            "1.0.0-alpha.1",  # Stage 2 spec: numeric pre-release id is newer than alphanumeric
            "1.0.0-beta",
            "1.0.0-beta.2",
            "1.0.0-beta.11",
            "1.0.0-rc.1",
            "1.0.0-1",
            "1.0.0",
            "1.0.1-0",
            "1.0.1",
        ],
        "heron": [
            "1.0.dev0",
            "1.0.dev2",
            "1.0a1",
            "1.0a2",
            "1.0b0",
            "1.0rc1",
            "1.0",
            "1.0.post0",
            "1.0.post2",
            "1.0.1",
            "9.9.9",
            "1!0.1.dev0",
            "1!0.1",
        ],
        "crane": [
            "1.0~alpha",
            "1.0~rc1-1",
            "1.0-0",
            "1.0-1",
            "1.0-2",
            "1.0-10",
            "1.0A-1",
            "1.0a-1",
            "1.0.1-1",
            "1.0+dfsg1-1",
            "1.0+dfsg2-1",
            "1.2-1",
            "1.10-1",
            "1:0.1~rc1-1",
            "1:0.1-1",
        ],
    }

    # Verify our reference keys agree strictly on every chain
    for eco, chain in chains.items():
        for a, b in zip(chain, chain[1:]):
            assert version_key(eco, a) < version_key(eco, b), f"ref order wrong: {eco} {a} vs {b}"

    # Verify against service via advisory fixed bounds & scan exposure
    for eco, chain in chains.items():
        pkg = f"ord-{eco}"
        for v in chain:
            assert_status(
                c.post("/releases", FEED_TOKEN, {"ecosystem": eco, "package": pkg, "version": v, "day": 0}, auto_idem=True),
                201,
            )
        for i in range(len(chain) - 1):
            lo, hi = chain[i], chain[i + 1]
            aid = f"O-{eco}-{i}"
            assert_status(
                c.post("/advisories", FEED_TOKEN, {
                    "advisory_id": aid, "ecosystem": eco, "package": pkg,
                    "ranges": [{"introduced": lo, "fixed": hi}],
                    "severity": 50, "likelihood": 10, "day": 0,
                }, auto_idem=True), 201,
            )
            assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 0, "packages": [{"ecosystem": eco, "package": pkg, "version": lo}]}, auto_idem=True), 200)
            e1 = assert_status(c.get(f"/exposures?deployment_id=d1&ecosystem={eco}", OPS_TOKEN), 200).json()["exposures"]
            assert [e["advisory_id"] for e in e1] == [aid], f"{eco} {lo} should be inside [{lo}, {hi})"
            assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 0, "packages": [{"ecosystem": eco, "package": pkg, "version": hi}]}, auto_idem=True), 200)
            e2 = assert_status(c.get(f"/exposures?deployment_id=d1&ecosystem={eco}", OPS_TOKEN), 200).json()["exposures"]
            assert e2 == [], f"{eco} {hi} should be outside [{lo}, {hi})"


def check_version_equivalence_and_spellings(c: Client) -> None:
    """Covers S2-008, S2-009."""
    c.reset_small()

    pairs = [
        ("wren", "1.0.0+build.1", "1.0.0+exp.99"),
        ("heron", "2.0", "0!2.0.0.0"),
        ("crane", "1.0", "0:01.00-0"),
    ]
    for eco, v_rel, v_alt in pairs:
        pkg = f"eq-{eco}"
        r = assert_status(
            c.post("/releases", FEED_TOKEN, {"ecosystem": eco, "package": pkg, "version": v_rel, "day": 0}, auto_idem=True),
            201,
        ).json()["release"]
        assert r["version"] == v_rel
        # Duplicate release via alternate spelling -> 409 already_released
        assert_error(
            c.post("/releases", FEED_TOKEN, {"ecosystem": eco, "package": pkg, "version": v_alt, "day": 0}, auto_idem=True),
            409, "already_released", f"{eco} {v_rel} == {v_alt}",
        )
        # Newer release for exposure/upgrade
        v_fix = {"wren": "2.0.0+rel", "heron": "3.0", "crane": "2.0-1"}[eco]
        assert_status(
            c.post("/releases", FEED_TOKEN, {"ecosystem": eco, "package": pkg, "version": v_fix, "day": 0}, auto_idem=True),
            201,
        )
        adv = assert_status(
            c.post("/advisories", FEED_TOKEN, {
                "advisory_id": f"EQ-{eco}", "ecosystem": eco, "package": pkg,
                "ranges": [{"introduced": v_alt, "fixed": v_fix}],
                "severity": 50, "likelihood": 10, "day": 0,
            }, auto_idem=True), 201,
        ).json()["advisory"]
        assert adv["ranges"] == [{"introduced": v_alt, "fixed": v_fix}]

        # Scan using alternate spelling -> kept verbatim in deployment and exposure
        dep = assert_status(
            c.post("/deployments/d1/scans", SCANNER_TOKEN, {
                "day": 0, "packages": [{"ecosystem": eco, "package": pkg, "version": v_alt}],
            }, auto_idem=True), 200,
        ).json()["deployment"]
        assert dep["packages"] == [{"ecosystem": eco, "package": pkg, "version": v_alt}]
        exps = assert_status(c.get(f"/exposures?ecosystem={eco}", OPS_TOKEN), 200).json()["exposures"]
        assert len(exps) == 1 and exps[0]["version"] == v_alt

        # Yank using alternate spelling echoes ORIGINAL release spelling
        yank = assert_status(
            c.post("/yanks", FEED_TOKEN, {"ecosystem": eco, "package": pkg, "version": v_alt, "day": 0}, auto_idem=True),
            200,
        ).json()["yank"]
        assert yank == {"ecosystem": eco, "package": pkg, "version": v_rel, "day": 0}


def check_shared_slots_and_plan_rules(c: Client) -> None:
    """Covers S2-006, S2-019, S2-020, S2-021."""
    c.reset_small()

    # Release crane libq (1.0-1 -> 1.0-2), heron libh (1.0 -> 2.0), plain libp (1.0.0 -> 1.1.0)
    for eco, pkg, vs in (
        ("crane", "libq", ("1.0-1", "1.0-2")),
        ("heron", "libh", ("1.0", "2.0")),
        ("wren", "libw", ("1.0.0", "1.1.0")),
        ("plain", "libp", ("1.0.0", "1.1.0")),
    ):
        for v in vs:
            assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": eco, "package": pkg, "version": v, "day": 0}, auto_idem=True), 201)
        assert_status(c.post("/advisories", FEED_TOKEN, {
            "advisory_id": f"S-{eco}", "ecosystem": eco, "package": pkg,
            "ranges": [{"introduced": None, "fixed": vs[1]}],
            "severity": 80, "likelihood": 100, "day": 0,
        }, auto_idem=True), 201)

    # All 3 deployments run crane libq (different spellings!), plain libp, and heron libh on d1/d2
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 0, "packages": [
        {"ecosystem": "crane", "package": "libq", "version": "1.0-1"},
        {"ecosystem": "plain", "package": "libp", "version": "1.0.0"},
    ]}, auto_idem=True), 200)
    assert_status(c.post("/deployments/d2/scans", SCANNER_TOKEN, {"day": 0, "packages": [
        {"ecosystem": "crane", "package": "libq", "version": "0:1.0-01"},
        {"ecosystem": "plain", "package": "libp", "version": "1.0.0"},
    ]}, auto_idem=True), 200)
    assert_status(c.post("/deployments/d3/scans", SCANNER_TOKEN, {"day": 0, "packages": [
        {"ecosystem": "crane", "package": "libq", "version": "1.0-1"},
        {"ecosystem": "plain", "package": "libp", "version": "1.0.0"},
    ]}, auto_idem=True), 200)

    # With slots=0 -> empty plan
    p0 = assert_status(c.post("/plans", OPS_TOKEN, {"day": 0, "slots": 0}, auto_idem=True), 201).json()["plan"]
    assert p0["upgrades"] == []

    # With slots=2 on day 7 (all 3 deployments windowed on 7%7==0):
    # crane libq -> 1.0-2 on d1,d2,d3 costs 1 slot; plain libp costs 1 slot each -> exactly 1 plain upgrade!
    p2 = assert_status(c.post("/plans", OPS_TOKEN, {"day": 7, "slots": 2}, auto_idem=True), 201).json()["plan"]
    cost = plan_slot_cost(p2["upgrades"])
    assert cost == 2, f"expected cost 2, got {cost} for {p2['upgrades']}"
    crane_u = [u for u in p2["upgrades"] if u["ecosystem"] == "crane"]
    plain_u = [u for u in p2["upgrades"] if u["ecosystem"] == "plain"]
    assert len(crane_u) == 3 and len(plain_u) == 1, f"unexpected split: {p2['upgrades']}"

    # Plan does not change running packages
    d1 = assert_status(c.get("/deployments/d1", OPS_TOKEN), 200).json()["deployment"]
    assert any(p["ecosystem"] == "crane" and p["version"] == "1.0-1" for p in d1["packages"])

    # Now test distinct versions in wren share NO slot: d1->1.1.0, d2->1.2.0
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": "libw", "version": "1.2.0", "day": 7}, auto_idem=True), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": "libw", "version": "2.0.0", "day": 7}, auto_idem=True), 201)
    assert_status(c.post("/advisories", FEED_TOKEN, {
        "advisory_id": "W-1", "ecosystem": "wren", "package": "libw",
        "ranges": [{"introduced": None, "fixed": "1.1.0"}],
        "severity": 50, "likelihood": 100, "day": 7,
    }, auto_idem=True), 201)
    # Remove crane/plain exposures on day 14 so only wren/libw matters
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 14, "packages": [
        {"ecosystem": "wren", "package": "libw", "version": "1.0.0"},
    ]}, auto_idem=True), 200)
    assert_status(c.post("/deployments/d2/scans", SCANNER_TOKEN, {"day": 14, "packages": [
        {"ecosystem": "wren", "package": "libw", "version": "1.0.0+b1"},
    ]}, auto_idem=True), 200)
    assert_status(c.post("/deployments/d3/scans", SCANNER_TOKEN, {"day": 14, "packages": []}, auto_idem=True), 200)
    pw = assert_status(c.post("/plans", OPS_TOKEN, {"day": 14, "slots": 1}, auto_idem=True), 201).json()["plan"]
    assert plan_slot_cost(pw["upgrades"]) == 1
    assert len(pw["upgrades"]) == 2
    assert all(same_ver("wren", u["version"], pw["upgrades"][0]["version"]) for u in pw["upgrades"])


def check_yanks_lifecycle_and_errors(c: Client) -> None:
    """Covers S2-003, S2-022, S2-023, S2-024, S2-025, S2-026, S2-047."""
    c.reset_small()

    assert_status(c.post("/releases", FEED_TOKEN, {"package": "libp", "version": "1.0.0", "day": 0}, auto_idem=True), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "heron", "package": "libh", "version": "2.0", "day": 0}, auto_idem=True), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "heron", "package": "libh", "version": "2.1", "day": 0}, auto_idem=True), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "heron", "package": "libh", "version": "3.0", "day": 0}, auto_idem=True), 201)

    # RBAC
    assert_error(c.post("/yanks", None, {"package": "libp", "version": "1.0.0", "day": 0}, auto_idem=True), 401, "unauthenticated")
    assert_error(c.post("/yanks", "bad", {"package": "libp", "version": "1.0.0", "day": 0}, auto_idem=True), 401, "unauthenticated")
    for tok in (SCANNER_TOKEN, OPS_TOKEN, TEAM_TOKENS["t1"]):
        assert_error(c.post("/yanks", tok, {"package": "libp", "version": "1.0.0", "day": 0}, auto_idem=True), 403, "forbidden")

    # Missing Idempotency-Key & extra field -> 422
    assert_error(c.post("/yanks", FEED_TOKEN, {"package": "libp", "version": "1.0.0", "day": 0}), 422, "validation_failed")
    assert_error(c.post("/yanks", FEED_TOKEN, {"package": "libp", "version": "1.0.0", "day": 0, "extra": 1}, auto_idem=True), 422, "validation_failed")

    # Unknown release -> 409 unknown_release
    assert_error(c.post("/yanks", FEED_TOKEN, {"ecosystem": "heron", "package": "libh", "version": "9.9", "day": 0}, auto_idem=True), 409, "unknown_release")

    # Yank with alternate spelling echoes ORIGINAL spelling "2.1"
    yk = c.keygen.next()
    ybody = {"ecosystem": "heron", "package": "libh", "version": "2.1.0", "day": 2}
    y1 = assert_status(c.post("/yanks", FEED_TOKEN, ybody, idem_key=yk), 200).json()["yank"]
    assert y1 == {"ecosystem": "heron", "package": "libh", "version": "2.1", "day": 2}

    # Already yanked with different spelling -> 409 already_yanked
    assert_error(c.post("/yanks", FEED_TOKEN, {"ecosystem": "heron", "package": "libh", "version": "0!2.1", "day": 2}, auto_idem=True), 409, "already_yanked")

    # Default ecosystem yank -> plain
    yp = assert_status(c.post("/yanks", FEED_TOKEN, {"package": "libp", "version": "1.0.0", "day": 2}, auto_idem=True), 200).json()["yank"]
    assert yp == {"ecosystem": "plain", "package": "libp", "version": "1.0.0", "day": 2}

    # Scan may still report yanked release
    assert_status(c.post("/advisories", FEED_TOKEN, {
        "advisory_id": "AY", "ecosystem": "heron", "package": "libh",
        "ranges": [{"introduced": None, "fixed": "2.1"}],
        "severity": 50, "likelihood": 100, "day": 3,
    }, auto_idem=True), 201)
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {
        "day": 3, "packages": [{"ecosystem": "heron", "package": "libh", "version": "2.0"}],
    }, auto_idem=True), 200)
    assert_status(c.post("/deployments/d2/scans", SCANNER_TOKEN, {
        "day": 3, "packages": [{"ecosystem": "heron", "package": "libh", "version": "2.1.0"}],
    }, auto_idem=True), 200)

    # Plan skips yanked 2.1 and chooses 3.0
    plan = assert_status(c.post("/plans", OPS_TOKEN, {"day": 3, "slots": 2}, auto_idem=True), 201).json()["plan"]
    assert plan["upgrades"] == [{"deployment_id": "d1", "ecosystem": "heron", "package": "libh", "version": "3.0"}]

    # Idempotent replay BEFORE stale_time (day 2 < highest day 3)
    y_replay = assert_status(c.post("/yanks", FEED_TOKEN, ybody, idem_key=yk), 200).json()["yank"]
    assert y_replay == y1
    # Key reuse with different body -> 409 idempotency_key_reuse
    assert_error(c.post("/yanks", FEED_TOKEN, {"ecosystem": "heron", "package": "libh", "version": "3.0", "day": 3}, idem_key=yk), 409, "idempotency_key_reuse")

    # Key survives feed token rotation
    new_feed = "s2-feed-rotated"
    assert_status(c.post("/tokens", OPS_TOKEN, {"role": "feed", "token": new_feed, "day": 3}, auto_idem=True), 200)
    y_after_rot = assert_status(c.post("/yanks", new_feed, ybody, idem_key=yk), 200).json()["yank"]
    assert y_after_rot == y1


def check_freezes_and_planning(c: Client) -> None:
    """Covers S2-020, S2-027, S2-028, S2-029, S2-030, S2-047."""
    c.reset_small()

    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": "libw", "version": "1.0.0", "day": 0}, auto_idem=True), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": "libw", "version": "2.0.0", "day": 0}, auto_idem=True), 201)
    assert_status(c.post("/advisories", FEED_TOKEN, {
        "advisory_id": "AF", "ecosystem": "wren", "package": "libw",
        "ranges": [{"introduced": None, "fixed": "2.0.0"}],
        "severity": 80, "likelihood": 100, "day": 0,
    }, auto_idem=True), 201)
    for d in ("d1", "d2"):
        assert_status(c.post(f"/deployments/{d}/scans", SCANNER_TOKEN, {"day": 0, "packages": [{"ecosystem": "wren", "package": "libw", "version": "1.0.0"}]}, auto_idem=True), 200)

    # RBAC
    assert_error(c.post("/freezes", None, {"deployment_id": "d1", "from": 1, "until": 2, "day": 0}, auto_idem=True), 401, "unauthenticated")
    for tok in (FEED_TOKEN, SCANNER_TOKEN):
        assert_error(c.post("/freezes", tok, {"deployment_id": "d1", "from": 1, "until": 2, "day": 0}, auto_idem=True), 403, "forbidden")
    # Other team's deployment -> 404, unknown deployment -> 404
    assert_error(c.post("/freezes", TEAM_TOKENS["t2"], {"deployment_id": "d1", "from": 1, "until": 2, "day": 0}, auto_idem=True), 404, "not_found")
    assert_error(c.post("/freezes", OPS_TOKEN, {"deployment_id": "nope", "from": 1, "until": 2, "day": 0}, auto_idem=True), 404, "not_found")

    # Validation: from < day, until < from, missing key, extra field
    assert_error(c.post("/freezes", OPS_TOKEN, {"deployment_id": "d1", "from": 0, "until": 2, "day": 1}, auto_idem=True), 422, "validation_failed")
    assert_error(c.post("/freezes", OPS_TOKEN, {"deployment_id": "d1", "from": 5, "until": 4, "day": 1}, auto_idem=True), 422, "validation_failed")
    assert_error(c.post("/freezes", OPS_TOKEN, {"deployment_id": "d1", "from": 2, "until": 4, "day": 1}), 422, "validation_failed")
    assert_error(c.post("/freezes", OPS_TOKEN, {"deployment_id": "d1", "from": 2, "until": 4, "day": 1, "reason": "x"}, auto_idem=True), 422, "validation_failed")

    # Team t1 freezes d1 for [3, 7] on day 1; ops freezes d2 for [10, 10] on day 2
    fk = c.keygen.next()
    fbody = {"deployment_id": "d1", "from": 3, "until": 7, "day": 1}
    f1 = assert_status(c.post("/freezes", TEAM_TOKENS["t1"], fbody, idem_key=fk), 201).json()["freeze"]
    assert f1 == {"deployment_id": "d1", "from": 3, "until": 7, "day": 1}

    f2 = assert_status(c.post("/freezes", OPS_TOKEN, {"deployment_id": "d2", "from": 10, "until": 10, "day": 2}, auto_idem=True), 201).json()["freeze"]
    assert f2 == {"deployment_id": "d2", "from": 10, "until": 10, "day": 2}

    # Day 2 (d1 window=[0,3] not on day 2; d2 not frozen) -> d2 upgraded
    p2 = assert_status(c.post("/plans", OPS_TOKEN, {"day": 2, "slots": 5}, auto_idem=True), 201).json()["plan"]
    assert [u["deployment_id"] for u in p2["upgrades"]] == ["d2"]

    # Day 3 (d1 IS in window 3%7==3, BUT frozen on [3,7]) -> only d2
    p3 = assert_status(c.post("/plans", OPS_TOKEN, {"day": 3, "slots": 5}, auto_idem=True), 201).json()["plan"]
    assert [u["deployment_id"] for u in p3["upgrades"]] == ["d2"]

    # Day 7 (d1 IS in window 7%7==0, AND until=7 inclusive -> STILL frozen) -> only d2
    p7 = assert_status(c.post("/plans", OPS_TOKEN, {"day": 7, "slots": 5}, auto_idem=True), 201).json()["plan"]
    assert [u["deployment_id"] for u in p7["upgrades"]] == ["d2"]

    # Day 10 (d1 in window 10%7==3 and unfrozen; d2 frozen on [10,10]) -> only d1
    p10 = assert_status(c.post("/plans", OPS_TOKEN, {"day": 10, "slots": 5}, auto_idem=True), 201).json()["plan"]
    assert [u["deployment_id"] for u in p10["upgrades"]] == ["d1"]

    # Idempotent replay BEFORE stale_time (day 1 < highest day 10)
    assert assert_status(c.post("/freezes", TEAM_TOKENS["t1"], fbody, idem_key=fk), 201).json()["freeze"] == f1
    # Reuse key with different body -> 409 idempotency_key_reuse
    assert_error(c.post("/freezes", TEAM_TOKENS["t1"], {"deployment_id": "d1", "from": 11, "until": 12, "day": 10}, idem_key=fk), 409, "idempotency_key_reuse")

    # Team token rotation preserves freeze key
    new_t1 = "s2-t1-rot"
    assert_status(c.post("/tokens", OPS_TOKEN, {"team_id": "t1", "token": new_t1, "day": 10}, auto_idem=True), 200)
    assert assert_status(c.post("/freezes", new_t1, fbody, idem_key=fk), 201).json()["freeze"] == f1


def check_order_stage2(c: Client) -> None:
    """Covers S2-047: auth -> RBAC -> body -> idempotency -> stale_time -> state."""
    c.reset_small()
    assert_status(c.post("/releases", FEED_TOKEN, {"package": "libz", "version": "1.0.0", "day": 5}, auto_idem=True), 201)

    # /yanks check order
    # 1. auth before RBAC
    assert_error(c.post("/yanks", "bad", {"package": "libz", "version": "bad", "day": 0}), 401, "unauthenticated")
    # 2. RBAC before body
    assert_error(c.post("/yanks", OPS_TOKEN, {"package": "libz", "version": "bad", "day": 0}), 403, "forbidden")
    # 3. body before stale_time
    assert_error(c.post("/yanks", FEED_TOKEN, {"package": "libz", "version": "bad", "day": 0}, auto_idem=True), 422, "validation_failed")
    # 4. stale_time before state (unknown_release)
    assert_error(c.post("/yanks", FEED_TOKEN, {"package": "libz", "version": "9.9.9", "day": 4}, auto_idem=True), 409, "stale_time")

    # /freezes check order
    assert_error(c.post("/freezes", "bad", {"deployment_id": "nope", "from": 0, "until": 0, "day": 0}), 401, "unauthenticated")
    assert_error(c.post("/freezes", FEED_TOKEN, {"deployment_id": "nope", "from": 0, "until": 0, "day": 0}), 403, "forbidden")
    assert_error(c.post("/freezes", OPS_TOKEN, {"deployment_id": "nope", "from": 0, "until": 0, "day": 1}, auto_idem=True), 422, "validation_failed")
    assert_error(c.post("/freezes", OPS_TOKEN, {"deployment_id": "nope", "from": 5, "until": 6, "day": 4}, auto_idem=True), 409, "stale_time")


def check_export_import_stage2(c: Client) -> None:
    """Covers S2-025, S2-029, S2-033."""
    c.reset_small()
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "heron", "package": "h", "version": "1.0", "day": 0}, auto_idem=True), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "heron", "package": "h", "version": "2.0", "day": 0}, auto_idem=True), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "heron", "package": "h", "version": "3.0", "day": 0}, auto_idem=True), 201)
    assert_status(c.post("/advisories", FEED_TOKEN, {
        "advisory_id": "AE", "ecosystem": "heron", "package": "h",
        "ranges": [{"introduced": None, "fixed": "2.0"}],
        "severity": 95, "likelihood": 200, "day": 1,
    }, auto_idem=True), 201)
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 2, "packages": [{"ecosystem": "heron", "package": "h", "version": "1.0.0"}]}, auto_idem=True), 200)
    yk = c.keygen.next()
    ybody = {"ecosystem": "heron", "package": "h", "version": "2.0.0", "day": 3}
    yresp = assert_status(c.post("/yanks", FEED_TOKEN, ybody, idem_key=yk), 200).json()
    fk = c.keygen.next()
    fbody = {"deployment_id": "d3", "from": 3, "until": 7, "day": 3}
    fresp = assert_status(c.post("/freezes", TEAM_TOKENS["t2"], fbody, idem_key=fk), 201).json()
    summary_before = assert_status(c.get("/summary", OPS_TOKEN), 200).json()
    exps_before = assert_status(c.get("/exposures", OPS_TOKEN), 200).json()

    doc = assert_status(c.get("/_test/export", timeout=10.0), 200).json()
    c.reset_small()
    assert_status(c.post("/_test/import", json_body=doc, timeout=10.0), 204)

    assert assert_status(c.get("/summary", OPS_TOKEN), 200).json() == summary_before
    assert assert_status(c.get("/exposures", OPS_TOKEN), 200).json() == exps_before
    # Replay yank and freeze idempotency keys
    assert assert_status(c.post("/yanks", FEED_TOKEN, ybody, idem_key=yk), 200).json() == yresp
    assert assert_status(c.post("/freezes", TEAM_TOKENS["t2"], fbody, idem_key=fk), 201).json() == fresp
    # Plan on day 3 respects yanked 2.0 -> upgrades to 3.0
    plan = assert_status(c.post("/plans", OPS_TOKEN, {"day": 3, "slots": 2}, auto_idem=True), 201).json()["plan"]
    assert plan["upgrades"] == [{"deployment_id": "d1", "ecosystem": "heron", "package": "h", "version": "3.0"}]


def check_upgrade_from_stage1_export(c2: Client, prev_url: str) -> None:
    """Covers S2-031, S2-032: play Stage 1, export, import into Stage 2, continue + replay."""
    c1 = Client(prev_url, KeyGen("s1u"))
    wait_healthy(prev_url, 30.0)
    c1.reset_small()

    rk = "u-rel-1"
    rbody = {"package": "libz", "version": "1.0.0", "day": 0}
    r_ok = assert_status(c1.post("/releases", FEED_TOKEN, rbody, idem_key=rk), 201)
    assert_status(c1.post("/releases", FEED_TOKEN, {"package": "libz", "version": "1.2.0", "day": 0}, auto_idem=True), 201)
    # Also record a completed refusal response in Stage 1
    ref_k = "u-ref-1"
    ref_body = {"package": "libz", "version": "1.0.0", "day": 0}
    r_ref = assert_error(c1.post("/releases", FEED_TOKEN, ref_body, idem_key=ref_k), 409, "already_released")

    assert_status(c1.post("/advisories", FEED_TOKEN, {
        "advisory_id": "S1-A1", "package": "libz",
        "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
        "severity": 75, "likelihood": 150, "day": 1,
    }, auto_idem=True), 201)
    assert_status(c1.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 2, "packages": [{"package": "libz", "version": "1.0.0"}]}, auto_idem=True), 200)
    assert_status(c1.post("/deployments/d1/changes", OPS_TOKEN, {"day": 3, "criticality": 5}, auto_idem=True), 200)
    assert_status(c1.post("/advisories/S1-A1/exploited", FEED_TOKEN, {"day": 4}, auto_idem=True), 200)
    new_scanner = "s1-scanner-rot"
    assert_status(c1.post("/tokens", OPS_TOKEN, {"role": "scanner", "token": new_scanner, "day": 5}, auto_idem=True), 200)
    p5 = assert_status(c1.post("/plans", OPS_TOKEN, {"day": 5, "slots": 1}, auto_idem=True), 201).json()["plan"]
    s1_sum = assert_status(c1.get("/summary", OPS_TOKEN), 200).json()

    doc = assert_status(c1.get("/_test/export", timeout=10.0), 200).json()
    assert_status(c2.post("/_test/import", json_body=doc, timeout=10.0), 204)

    # Summary matches; old scanner token rejected; new scanner token works
    assert assert_status(c2.get("/summary", OPS_TOKEN), 200).json() == s1_sum
    assert_error(c2.post("/deployments/d2/scans", SCANNER_TOKEN, {"day": 5, "packages": []}, auto_idem=True), 401, "unauthenticated")

    # All imported packages/exposures/advisories are in `plain`
    dep = assert_status(c2.get("/deployments/d1", OPS_TOKEN), 200).json()["deployment"]
    assert dep["packages"] == [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}]
    assert dep["criticality"] == 5
    exps = assert_status(c2.get("/exposures?ecosystem=plain", OPS_TOKEN), 200).json()["exposures"]
    assert len(exps) == 1 and exps[0]["ecosystem"] == "plain" and exps[0]["exploited"] is True
    assert assert_status(c2.get("/exposures?ecosystem=wren", OPS_TOKEN), 200).json()["exposures"] == []

    # Completed Stage 1 responses replay identically (even with day 0 < highest day 5)
    r_ok_2 = assert_status(c2.post("/releases", FEED_TOKEN, rbody, idem_key=rk), 201)
    assert r_ok_2.json() == r_ok.json()
    r_ref_2 = assert_error(c2.post("/releases", FEED_TOKEN, ref_body, idem_key=ref_k), 409, "already_released")
    assert r_ref_2.json() == r_ref.json()

    # Old day 5 plan still blocks duplicate plan
    assert_error(c2.post("/plans", OPS_TOKEN, {"day": 5, "slots": 1}, auto_idem=True), 409, "already_planned")
    # Continue quarter in Stage 2: add heron package, yank, freeze, plan on day 7
    assert_status(c2.post("/releases", FEED_TOKEN, {"ecosystem": "heron", "package": "libz", "version": "1.0", "day": 6}, auto_idem=True), 201)
    assert_status(c2.post("/yanks", FEED_TOKEN, {"package": "libz", "version": "1.2.0", "day": 6}, auto_idem=True), 200)
    assert_status(c2.post("/deployments/d1/scans", new_scanner, {"day": 6, "packages": [
        {"package": "libz", "version": "1.0.0"},
        {"ecosystem": "heron", "package": "libz", "version": "1.0"},
    ]}, auto_idem=True), 200)
    # Plain libz 1.2.0 is yanked -> day 7 plan produces empty upgrades (no other newer plain release)
    p7 = assert_status(c2.post("/plans", OPS_TOKEN, {"day": 7, "slots": 2}, auto_idem=True), 201).json()["plan"]
    assert p7["upgrades"] == [] and p5["day"] == 5


# --- Concurrency & Durability ---------------------------------------------------------

def check_concurrency_50_stage2(c: Client) -> None:
    """Covers S2-044: 50-way idempotent yank/freeze race + 50-way mixed R/W."""
    c.reset_small()
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "heron", "package": "rc", "version": "1.0", "day": 0}, auto_idem=True), 201)
    for i in range(10):
        assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": f"p{i}", "version": "1.0.0", "day": 0}, auto_idem=True), 201)

    # 50-way identical yank race
    yk = c.keygen.next()
    ybody = {"ecosystem": "heron", "package": "rc", "version": "1.0.0", "day": 1}

    def yank_one(_: int) -> Response:
        return c.post("/yanks", FEED_TOKEN, ybody, idem_key=yk, timeout=1.0)

    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as ex:
        results = list(ex.map(yank_one, range(50)))
    assert all(r.status == 200 for r in results), f"yank race statuses: {[r.status for r in results]}"
    first = results[0].json()
    assert first["yank"]["version"] == "1.0"
    assert all(r.json() == first for r in results)

    # 50-way mixed R/W (freezes, releases, reads)
    def mixed_one(i: int) -> Response:
        if i % 5 == 0:
            return c.post("/freezes", OPS_TOKEN, {"deployment_id": "d1", "from": 2, "until": 5, "day": 1}, auto_idem=True, timeout=1.0)
        if i % 5 == 1:
            return c.post("/releases", FEED_TOKEN, {"ecosystem": "crane", "package": f"m{i}", "version": "1.0-1", "day": 1}, auto_idem=True, timeout=1.0)
        if i % 5 == 2:
            return c.get("/exposures?ecosystem=wren", OPS_TOKEN, timeout=1.0)
        if i % 5 == 3:
            return c.get("/summary", OPS_TOKEN, timeout=1.0)
        return c.get("/deployments/d1", TEAM_TOKENS["t1"], timeout=1.0)

    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as ex:
        mres = list(ex.map(mixed_one, range(50)))
    for i, r in enumerate(mres):
        want = 201 if (i % 5 in (0, 1)) else 200
        assert_status(r, want, f"mixed idx={i}")


def check_durability_sigkill_stage2(c: Client, restart_cmd: str) -> None:
    """Covers S2-025, S2-029, S2-045."""
    c.reset_small()
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "crane", "package": "dk", "version": "1.0-1", "day": 0}, auto_idem=True), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "crane", "package": "dk", "version": "1.0-2", "day": 0}, auto_idem=True), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "crane", "package": "dk", "version": "2.0-1", "day": 0}, auto_idem=True), 201)
    assert_status(c.post("/advisories", FEED_TOKEN, {
        "advisory_id": "AD", "ecosystem": "crane", "package": "dk",
        "ranges": [{"introduced": None, "fixed": "1.0-2"}],
        "severity": 90, "likelihood": 100, "day": 1,
    }, auto_idem=True), 201)
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 1, "packages": [{"ecosystem": "crane", "package": "dk", "version": "0:1.0-01"}]}, auto_idem=True), 200)
    yk = c.keygen.next()
    ybody = {"ecosystem": "crane", "package": "dk", "version": "0:1.0-02", "day": 2}
    yresp = assert_status(c.post("/yanks", FEED_TOKEN, ybody, idem_key=yk), 200).json()
    fk = c.keygen.next()
    fbody = {"deployment_id": "d2", "from": 3, "until": 5, "day": 2}
    fresp = assert_status(c.post("/freezes", TEAM_TOKENS["t1"], fbody, idem_key=fk), 201).json()
    sum_before = assert_status(c.get("/summary", OPS_TOKEN), 200).json()

    subprocess.run(shlex.split(restart_cmd), check=True, timeout=60)
    wait_healthy(c.base_url, 60.0)

    assert assert_status(c.get("/summary", OPS_TOKEN), 200).json() == sum_before
    assert assert_status(c.post("/yanks", FEED_TOKEN, ybody, idem_key=yk), 200).json() == yresp
    assert assert_status(c.post("/freezes", TEAM_TOKENS["t1"], fbody, idem_key=fk), 201).json() == fresp
    # Plan on day 7 (d1 windowed on 0) must still skip yanked 1.0-2 and pick 2.0-1
    plan = assert_status(c.post("/plans", OPS_TOKEN, {"day": 7, "slots": 2}, auto_idem=True), 201).json()["plan"]
    assert plan["upgrades"] == [{"deployment_id": "d1", "ecosystem": "crane", "package": "dk", "version": "2.0-1"}]


# --- Volume & Timing ------------------------------------------------------------------

def check_volume_180d_stage2_and_timing(c: Client, seed: int) -> dict[str, Any]:
    """Covers S2-020, S2-021, S2-030, S2-046: full max-scale 180-day Stage 2 simulation."""
    rng = random.Random(seed)
    n_teams, n_deps, n_pkgs, n_advs, n_days = 20, 300, 100, 600, 180

    team_toks = {f"t{i:02d}": f"v2-t-{i:02d}" for i in range(n_teams)}
    dep_meta: dict[str, dict[str, Any]] = {}
    deployments_cfg = []
    for i in range(n_deps):
        did = f"d{i:03d}"
        tid = f"t{i % n_teams:02d}"
        crit = rng.randint(1, 5)
        wins = sorted(rng.sample(range(7), rng.randint(2, 5)))
        dep_meta[did] = {"team_id": tid, "criticality": crit, "windows": wins}
        deployments_cfg.append({"deployment_id": did, "team_id": tid, "criticality": crit, "windows": wins})

    assert_status(c.post("/_test/reset", json_body={
        "teams": [{"team_id": t, "token": tok} for t, tok in team_toks.items()],
        "deployments": deployments_cfg,
        "feed_token": FEED_TOKEN,
        "scanner_token": SCANNER_TOKEN,
        "ops_token": OPS_TOKEN,
    }, timeout=10.0), 204)

    # 100 packages spread across 4 ecosystems with shared names (~1/3 overlap)
    distinct = 67
    pkg_keys: list[tuple[str, str]] = []
    for i in range(n_pkgs):
        eco = ECOSYSTEMS[(i + 2 * (i // distinct)) % 4]
        pkg_keys.append((eco, f"lib{i % distinct + 1:03d}"))
    assert len(set(pkg_keys)) == n_pkgs, f"duplicate pkg_keys generated: {len(set(pkg_keys))} != {n_pkgs}"

    def mk_ver(eco: str, idx: int) -> str:
        if eco == "plain":
            return f"{1 + idx // 10}.{idx % 10}.0"
        if eco == "wren":
            base = f"{1 + idx // 10}.{idx % 10}.0"
            return f"{base}-rc.{idx % 3}" if idx % 5 == 1 else base
        if eco == "heron":
            ep = f"{idx // 25}!" if idx >= 25 else ""
            return f"{ep}{1 + (idx % 10)}.{idx % 4}"
        ep = f"{idx // 25}:" if idx >= 25 else ""
        return f"{ep}{1 + (idx % 10)}.{idx % 4}-{1 + idx % 2}"

    def alt_spell(eco: str, v: str) -> str:
        if eco == "wren" and "+" not in v and rng.random() < 0.25:
            return f"{v}+b{rng.randint(1, 9)}"
        if eco == "heron" and rng.random() < 0.25:
            return f"0!{v}" if "!" not in v else v
        if eco == "crane" and rng.random() < 0.25:
            return f"0:{v}" if ":" not in v else v
        return v

    # Generate ~29 versions per package (2,900 releases total, strictly ordered)
    pkg_versions: dict[tuple[str, str], list[str]] = {}
    for k in pkg_keys:
        eco = k[0]
        vers = [mk_ver(eco, j) for j in range(29)]
        vers.sort(key=lambda x: version_key(eco, x))
        # Deduplicate equivalent keys just in case
        dedup: list[str] = []
        seen: set[tuple] = set()
        for v in vers:
            vk = version_key(eco, v)
            if vk not in seen:
                seen.add(vk)
                dedup.append(v)
        pkg_versions[k] = dedup

    c.timings.clear()
    c.record_timings = True

    # Release first 5 versions per package on day 0
    released: dict[tuple[str, str], list[str]] = {k: [] for k in pkg_keys}
    yanked: dict[tuple[str, str], set[tuple]] = {k: set() for k in pkg_keys}
    frozen: dict[str, list[tuple[int, int]]] = {d: [] for d in dep_meta}
    running: dict[str, dict[tuple[str, str], str]] = {d: {} for d in dep_meta}
    advisories: dict[str, dict[str, Any]] = {}
    open_exp: dict[tuple[str, str], int] = {}  # (dep, adv) -> fix_by

    for k in pkg_keys:
        for v in pkg_versions[k][:5]:
            assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": k[0], "package": k[1], "version": v, "day": 0}, auto_idem=True, timing_label="POST /releases"), 201)
            released[k].append(v)

    # Initial scans: 20-30 packages per deployment
    for d in dep_meta:
        chosen = rng.sample(pkg_keys, rng.randint(20, 30))
        pkgs_payload = []
        for k in chosen:
            v = alt_spell(k[0], rng.choice(released[k][:4]))
            running[d][k] = v
            pkgs_payload.append({"ecosystem": k[0], "package": k[1], "version": v})
        assert_status(c.post(f"/deployments/{d}/scans", SCANNER_TOKEN, {"day": 0, "packages": pkgs_payload}, auto_idem=True, timing_label="POST /deployments/{id}/scans"), 200)

    def sync_exposures(day: int, deps: list[str], adv_ids: list[str]) -> None:
        for d in deps:
            for aid in adv_ids:
                adv = advisories[aid]
                k = (adv["ecosystem"], adv["package"])
                v = running[d].get(k)
                exposed = v is not None and in_ranges(k[0], v, adv["ranges"])
                if exposed and (d, aid) not in open_exp:
                    open_exp[(d, aid)] = fix_by(day, adv["severity"])
                elif not exposed and (d, aid) in open_exp:
                    del open_exp[(d, aid)]

    def day_loss(day: int) -> int:
        total = 0
        for (d, aid), fb in open_exp.items():
            adv = advisories[aid]
            crit = dep_meta[d]["criticality"]
            mult = 10 if (adv["exploited_day"] is not None and adv["exploited_day"] <= day) else 1
            if day > fb:
                mult *= 5
            total += crit * adv["severity"] * mult
        return total

    next_adv = 0
    total_loss = 0
    total_releases = sum(len(v) for v in released.values())
    rel_idx = {k: 5 for k in pkg_keys}
    yank_count = 0
    freeze_count = 0

    for day in range(n_days):
        # Releases (~13/day until exhausted)
        new_rels = 0
        for k in rng.sample(pkg_keys, min(14, n_pkgs)):
            idx = rel_idx[k]
            if idx < len(pkg_versions[k]) and new_rels < 14:
                v = pkg_versions[k][idx]
                rel_idx[k] += 1
                assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": k[0], "package": k[1], "version": v, "day": day}, auto_idem=True, timing_label="POST /releases"), 201)
                released[k].append(v)
                total_releases += 1
                new_rels += 1

        # Advisories (~3-4/day up to 600)
        new_adv_ids = []
        target_adv = min(n_advs, (day + 1) * n_advs // n_days)
        while next_adv < target_adv:
            k = rng.choice(pkg_keys)
            eco = k[0]
            rlist = released[k]
            fix_v = rlist[rng.randint(1, len(rlist) - 1)]
            aid = f"V2-A{next_adv:04d}"
            next_adv += 1
            sev = rng.randint(10, 100)
            body = {
                "advisory_id": aid, "ecosystem": eco, "package": k[1],
                "ranges": [{"introduced": None, "fixed": fix_v}],
                "severity": sev, "likelihood": rng.randint(1, 1000), "day": day,
            }
            assert_status(c.post("/advisories", FEED_TOKEN, body, auto_idem=True, timing_label="POST /advisories"), 201)
            advisories[aid] = {**body, "exploited_day": None}
            new_adv_ids.append(aid)
        if new_adv_ids:
            sync_exposures(day, list(dep_meta), new_adv_ids)

        # Occasional exploit flag
        if advisories and day % 3 == 0:
            unexp = [a for a, obj in advisories.items() if obj["exploited_day"] is None]
            if unexp:
                aid = rng.choice(unexp)
                assert_status(c.post(f"/advisories/{aid}/exploited", FEED_TOKEN, {"day": day}, auto_idem=True, timing_label="POST /advisories/{id}/exploited"), 200)
                advisories[aid]["exploited_day"] = day

        # Occasional yank (on older non-only release)
        if day > 2 and day % 4 == 0:
            cand_k = [k for k in pkg_keys if len(released[k]) >= 3]
            if cand_k:
                k = rng.choice(cand_k)
                y_cand = [v for v in released[k][-3:] if version_key(k[0], v) not in yanked[k]]
                if y_cand:
                    yv = rng.choice(y_cand)
                    assert_status(c.post("/yanks", FEED_TOKEN, {"ecosystem": k[0], "package": k[1], "version": alt_spell(k[0], yv), "day": day}, auto_idem=True, timing_label="POST /yanks"), 200)
                    yanked[k].add(version_key(k[0], yv))
                    yank_count += 1

        # Occasional freeze
        if day % 3 == 1:
            d = rng.choice(list(dep_meta))
            f_from = day + rng.randint(0, 3)
            f_until = f_from + rng.randint(0, 5)
            tok = OPS_TOKEN if rng.random() < 0.5 else team_toks[dep_meta[d]["team_id"]]
            assert_status(c.post("/freezes", tok, {"deployment_id": d, "from": f_from, "until": f_until, "day": day}, auto_idem=True, timing_label="POST /freezes"), 201)
            frozen[d].append((f_from, f_until))
            freeze_count += 1

        # Plan (half slots like Stage 2 world)
        slots = rng.randint(10, 25)
        plan = assert_status(
            c.post("/plans", OPS_TOKEN, {"day": day, "slots": slots}, auto_idem=True, timing_label="POST /plans"),
            201,
        ).json()["plan"]
        upgrades = plan["upgrades"]
        cost = plan_slot_cost(upgrades)
        if cost > slots:
            raise AssertionError(f"day {day}: slot cost {cost} > slots {slots}")
        seen_dp: set[tuple[str, str, str]] = set()
        touched_deps: dict[str, dict[tuple[str, str], str]] = {}
        for u in upgrades:
            d = u["deployment_id"]
            k = (u["ecosystem"], u["package"])
            if (d, k[0], k[1]) in seen_dp:
                raise AssertionError(f"day {day}: duplicate upgrade {d} {k}")
            seen_dp.add((d, k[0], k[1]))
            if (day % 7) not in dep_meta[d]["windows"]:
                raise AssertionError(f"day {day}: upgrade of out-of-window {d}")
            if any(a <= day <= b for a, b in frozen[d]):
                raise AssertionError(f"day {day}: upgrade of frozen {d}")
            if k not in running[d]:
                raise AssertionError(f"day {day}: upgrade of unrun pkg {d} {k}")
            vk = version_key(k[0], u["version"])
            if vk in yanked[k]:
                raise AssertionError(f"day {day}: upgrade to yanked {k} {u['version']}")
            if vk <= version_key(k[0], running[d][k]):
                raise AssertionError(f"day {day}: non-newer upgrade {d} {k} {running[d][k]} -> {u['version']}")
            if not any(version_key(k[0], r) == vk for r in released[k]):
                raise AssertionError(f"day {day}: unreleased upgrade {k} {u['version']}")
            touched_deps.setdefault(d, {})[k] = u["version"]

        # Rule 4 check if cost < slots
        if cost < slots:
            chosen_groups = {
                (u["ecosystem"], u["package"], version_key(u["ecosystem"], u["version"]))
                for u in upgrades if u["ecosystem"] != "plain"
            }
            for (d, aid) in open_exp:
                if (day % 7) not in dep_meta[d]["windows"]:
                    continue
                if any(a <= day <= b for a, b in frozen[d]):
                    continue
                adv = advisories[aid]
                k = (adv["ecosystem"], adv["package"])
                if (d, k[0], k[1]) in seen_dp:
                    continue
                cur_vk = version_key(k[0], running[d][k])
                for rv in released[k]:
                    rvk = version_key(k[0], rv)
                    if rvk > cur_vk and rvk not in yanked[k] and not in_ranges(k[0], rv, adv["ranges"]):
                        raise AssertionError(
                            f"day {day}: rule 4 violated (cost={cost}<slots={slots}), {d}/{aid} closable by {k} {rv}"
                        )

        # Apply upgrades via scans
        for d, changes in touched_deps.items():
            for k, new_v in changes.items():
                running[d][k] = new_v
            payload = [{"ecosystem": k[0], "package": k[1], "version": v} for k, v in running[d].items()]
            assert_status(c.post(f"/deployments/{d}/scans", SCANNER_TOKEN, {"day": day, "packages": payload}, auto_idem=True, timing_label="POST /deployments/{id}/scans"), 200)
        if touched_deps:
            sync_exposures(day, list(touched_deps), list(advisories))

        # Check summary every 15 days + final day
        if day % 15 == 0 or day == n_days - 1:
            s = assert_status(c.get("/summary", OPS_TOKEN, timing_label="GET /summary"), 200).json()
            want_risk = day_loss(day)
            if s["day"] != day or s["open_exposures"] != len(open_exp) or s["risk"] != want_risk:
                raise AssertionError(
                    f"day {day} summary mismatch: got {s}, want day={day} open={len(open_exp)} risk={want_risk}"
                )
            assert_status(c.get("/exposures?limit=100", OPS_TOKEN, timing_label="GET /exposures"), 200)
            assert_status(c.get(f"/exposures?ecosystem={ECOSYSTEMS[day % 4]}&limit=100", OPS_TOKEN, timing_label="GET /exposures"), 200)

        total_loss += day_loss(day)

    c.record_timings = False

    by_label: dict[str, list[float]] = {}
    for row in c.timings:
        by_label.setdefault(row["label"], []).append(row["ms"])
    per_endpoint_max = {lbl: round(max(vals), 2) for lbl, vals in sorted(by_label.items())}
    slowest_row = max(c.timings, key=lambda r: r["ms"])
    over_05_rows = [r for r in c.timings if r["ms"] > 500.0]
    over_10_rows = [r for r in c.timings if r["ms"] > 1000.0]
    over_05 = len(over_05_rows)
    over_10 = len(over_10_rows)
    summary_msg = (
        f"loss={total_loss} releases={total_releases} advs={next_adv} yanks={yank_count} "
        f"freezes={freeze_count} reqs={len(c.timings)} per_endpoint_max_ms={per_endpoint_max} "
        f"slowest={slowest_row} over_0.5s={over_05} over_1.0s={over_10} "
        f"slow_rows={over_05_rows[:20]}"
    )
    assert over_10 == 0, f"{over_10} requests exceeded 1.0s limit; {summary_msg}"
    assert over_05 == 0, f"{over_05} requests exceeded 0.5s half-limit; {summary_msg}"

    return {
        "seed": seed,
        "teams": n_teams,
        "deployments": n_deps,
        "packages": n_pkgs,
        "releases": total_releases,
        "advisories": next_adv,
        "yanks": yank_count,
        "freezes": freeze_count,
        "days": n_days,
        "loss": total_loss,
        "requests_timed": len(c.timings),
        "slowest": slowest_row,
        "over_0.5s": over_05,
        "over_1.0s": over_10,
        "per_endpoint_max_ms": per_endpoint_max,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--previous-base-url", default=None)
    ap.add_argument("--restart-cmd", default=None)
    ap.add_argument("--mode", choices=("functional", "upgrade", "concurrency", "durability", "volume", "all"), default="all")
    ap.add_argument("--seed", type=int, default=20261222)
    ap.add_argument("--out-dir", default=".")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    wait_healthy(args.base_url, 60.0)
    c = Client(args.base_url, KeyGen("s2"))

    checks: list[tuple[str, Callable[[], Any]]] = []
    if args.mode in ("functional", "all"):
        checks.extend([
            ("ecosystems_isolation_and_ordering", lambda: check_ecosystems_isolation_and_ordering(c)),
            ("exposures_ecosystem_filter_and_pagination", lambda: check_exposures_ecosystem_filter_and_pagination(c)),
            ("version_validation_all_ecosystems", lambda: check_version_validation_all_ecosystems(c)),
            ("version_ordering_all_ecosystems", lambda: check_version_ordering_all_ecosystems(c)),
            ("version_equivalence_and_spellings", lambda: check_version_equivalence_and_spellings(c)),
            ("shared_slots_and_plan_rules", lambda: check_shared_slots_and_plan_rules(c)),
            ("yanks_lifecycle_and_errors", lambda: check_yanks_lifecycle_and_errors(c)),
            ("freezes_and_planning", lambda: check_freezes_and_planning(c)),
            ("check_order_stage2", lambda: check_order_stage2(c)),
            ("export_import_stage2", lambda: check_export_import_stage2(c)),
        ])
    if args.mode in ("upgrade", "all"):
        if args.previous_base_url:
            checks.append(("upgrade_from_stage1_export", lambda: check_upgrade_from_stage1_export(c, args.previous_base_url)))
        elif args.mode == "upgrade":
            raise SystemExit("--previous-base-url is required for --mode upgrade")
    if args.mode in ("concurrency", "all"):
        checks.append(("concurrency_50_stage2", lambda: check_concurrency_50_stage2(c)))
    if args.mode in ("durability", "all"):
        if args.restart_cmd:
            checks.append(("durability_sigkill_stage2", lambda: check_durability_sigkill_stage2(c, args.restart_cmd)))
        elif args.mode == "durability":
            raise SystemExit("--restart-cmd is required for --mode durability")
    if args.mode in ("volume", "all"):
        checks.append(("volume_180d_stage2_and_timing", lambda: check_volume_180d_stage2_and_timing(c, args.seed)))

    results = []
    passed = failed = 0
    for name, fn in checks:
        t0 = time.perf_counter()
        try:
            detail = fn()
            dt = round((time.perf_counter() - t0) * 1000.0, 2)
            print(f"[PASS] {name} ({dt} ms)")
            results.append({"name": name, "status": "PASS", "ms": dt, "detail": detail})
            passed += 1
        except Exception as exc:  # noqa: BLE001
            dt = round((time.perf_counter() - t0) * 1000.0, 2)
            print(f"[FAIL] {name} ({dt} ms): {exc}")
            results.append({"name": name, "status": "FAIL", "ms": dt, "error": str(exc)})
            failed += 1

    skipped = 0
    if args.mode == "all":
        if not args.previous_base_url:
            print("[SKIP] upgrade_from_stage1_export (no --previous-base-url)")
            results.append({"name": "upgrade_from_stage1_export", "status": "SKIP"})
            skipped += 1
        if not args.restart_cmd:
            print("[SKIP] durability_sigkill_stage2 (no --restart-cmd)")
            results.append({"name": "durability_sigkill_stage2", "status": "SKIP"})
            skipped += 1

    report = {
        "mode": args.mode,
        "base_url": args.base_url,
        "previous_base_url": args.previous_base_url,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "results": results,
    }
    out_path = os.path.join(args.out_dir, f"verify-stage2-{args.mode}.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(f"\nSummary: {passed} passed, {failed} failed, {skipped} skipped -> {out_path}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
