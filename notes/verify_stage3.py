#!/usr/bin/env python3
"""Independent Stage 3 verification suite for the Exposure service (black-box).

Pure Python stdlib (no third-party dependencies). Covers all Stage 3 API parts:
- Release `requires` validation, ecosystem inheritance, forward refs, spelling, idempotency
- Top-level packages and exposure `via` (chains, diamonds, cycles, isolation, missing targets)
- Plan Rule 3 compatibility (requirements OF and ON upgraded packages, simultaneous upgrades)
- Plan Rule 4 closure-by-set (spec bundle example, shared slots, yanks, freezes, multi-hop)
- Historical `as_of` reads on /exposures, /summary, /deployments/{id} & check order
- Stage 3 export/import round-trip preserving requires, via, and full as_of history
- Stage 2 -> Stage 3 upgrade export/import compatibility + as_of floor (--previous-base-url)
- 50-in-flight concurrency mixing Stage 3 mutations and as_of reads
- SIGKILL durability (--restart-cmd)
- 180-day max-volume simulation across 4 ecosystems with deps, bundle waves, as_of & timing

Usage:
  python3 notes/verify_stage3.py --base-url http://127.0.0.1:19403 --mode all \
    --previous-base-url http://127.0.0.1:19402 \
    --restart-cmd "docker restart --signal KILL r7-verifier-s3-svc" \
    --out-dir /mnt/c/df/r7/work/verify-s3-run1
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
from dataclasses import dataclass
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

FEED_TOKEN = "s3-feed-tok"
SCANNER_TOKEN = "s3-scanner-tok"
OPS_TOKEN = "s3-ops-tok"
TEAM_TOKENS = {"t1": "s3-team-t1", "t2": "s3-team-t2"}


# --- Version & range reference (Stage 2 spec) -----------------------------------------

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
        pre = m.group(4)
        if pre is None:
            return (core, 1, ())
        parts = []
        for ident in pre.split("."):
            if ident.isdigit():
                if not re.fullmatch(_N, ident):
                    raise ValueError(f"invalid numeric wren prerelease id: {ident!r}")
                parts.append((1, int(ident), ""))
            else:
                parts.append((0, 0, ident))
        return (core, 0, tuple(parts))
    if ecosystem == "heron":
        m = _HERON_RE.fullmatch(text)
        if not m:
            raise ValueError(f"invalid heron version: {text!r}")
        epoch = int(m.group(1) or "0")
        rel = [int(x) for x in m.group(2).split(".")]
        while len(rel) > 1 and rel[-1] == 0:
            rel.pop()
        if m.group(3):
            suf = (_HERON_RANK[m.group(3)], int(m.group(4)))
        elif m.group(5):
            suf = (_HERON_RANK[m.group(5)], int(m.group(6)))
        else:
            suf = (_HERON_RANK[None], 0)
        return (epoch, tuple(rel), suf)
    if ecosystem == "crane":
        m = _CRANE_RE.fullmatch(text)
        if not m:
            raise ValueError(f"invalid crane version: {text!r}")
        epoch = int(m.group(1) or "0")
        up, rev = m.group(2), m.group(3) or "0"
        if any(len(d) > 9 for d in re.findall(r"[0-9]+", up)) or any(
            len(d) > 9 for d in re.findall(r"[0-9]+", rev)
        ):
            raise ValueError(f"crane digit run >9: {text!r}")
        return (epoch, _crane_part(up), _crane_part(rev))
    raise ValueError(f"unknown ecosystem: {ecosystem!r}")


def same_version(eco: str, a: str, b: str) -> bool:
    return version_key(eco, a) == version_key(eco, b)


def older_version(eco: str, a: str, b: str) -> bool:
    return version_key(eco, a) < version_key(eco, b)


def in_range(eco: str, v: str, rng: dict) -> bool:
    vk = version_key(eco, v)
    low, high = rng.get("introduced"), rng.get("fixed")
    if low is not None and vk < version_key(eco, low):
        return False
    if high is not None and vk >= version_key(eco, high):
        return False
    return True


def inside_ranges(eco: str, v: str, ranges: list[dict]) -> bool:
    return any(in_range(eco, v, r) for r in ranges)


def fix_by_for(opened_day: int, severity: int) -> int:
    for floor, days in _BANDS:
        if severity >= floor:
            return opened_day + days
    return opened_day + 180


def exposure_weight(severity: int, likelihood: int, criticality: int,
                    exploited: bool, overdue: bool) -> int:
    w = criticality * severity
    if exploited:
        w *= 10
    if overdue:
        w *= 5
    return w


def slot_cost(upgrades: list[dict]) -> int:
    shared = set()
    plain = 0
    for u in upgrades:
        eco = u.get("ecosystem", "plain")
        if eco == "plain":
            plain += 1
        else:
            shared.add((eco, u["package"], version_key(eco, u["version"])))
    return plain + len(shared)


def compute_tops(running: dict[str, str], needs_fn: Callable[[str, str], list[tuple[str, dict]]]) -> dict[str, list[str]]:
    edges = {k: [d for d, _ in needs_fn(k, v) if d in running] for k, v in running.items()}
    required = {d for ds in edges.values() for d in ds}
    via: dict[str, set[str]] = {k: set() for k in running}
    for top in sorted(set(running) - required):
        seen, stack = set(), [top]
        while stack:
            cur = stack.pop()
            if cur not in seen:
                seen.add(cur)
                via[cur].add(top.split("/", 1)[1])
                stack.extend(edges[cur])
    return {k: sorted(v) for k, v in via.items()}


# --- HTTP helper ----------------------------------------------------------------------

@dataclass
class Resp:
    status: int
    body: Any
    raw: bytes
    ms: float


class Client:
    def __init__(self, base_url: str, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._key_seq = 0

    def next_key(self, prefix: str = "k") -> str:
        self._key_seq += 1
        return f"{prefix}-{self._key_seq}-{random.getrandbits(32):08x}"

    def req(self, method: str, path: str, *, token: str | None = None,
            body: Any = None, params: dict | None = None,
            idempotency_key: str | None = None, timeout: float | None = None) -> Resp:
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers: dict[str, str] = {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        if idempotency_key is not None:
            headers["Idempotency-Key"] = idempotency_key
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        r = urllib.request.Request(url, data=data, headers=headers, method=method)
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(r, timeout=timeout or self.timeout) as resp:
                raw = resp.read()
                ms = (time.perf_counter() - t0) * 1000.0
                parsed = json.loads(raw.decode("utf-8")) if raw else None
                return Resp(resp.status, parsed, raw, ms)
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            ms = (time.perf_counter() - t0) * 1000.0
            try:
                parsed = json.loads(raw.decode("utf-8")) if raw else None
            except Exception:
                parsed = raw.decode("utf-8", errors="replace")
            return Resp(exc.code, parsed, raw, ms)
        except Exception as exc:
            ms = (time.perf_counter() - t0) * 1000.0
            raise TimeoutError(f"{method} {path} failed after {ms:.1f} ms: {exc}") from exc

    def post(self, path: str, token: str, body: Any, key: str | None = None, timeout: float | None = None) -> Resp:
        return self.req("POST", path, token=token, body=body,
                        idempotency_key=self.next_key() if key is None else key, timeout=timeout)

    def get(self, path: str, token: str | None = None, params: dict | None = None, timeout: float | None = None) -> Resp:
        return self.req("GET", path, token=token, params=params, timeout=timeout)

    def get_all_exposures(self, token: str, **params) -> list[dict]:
        rows: list[dict] = []
        after = None
        while True:
            q = {"limit": 200, **params}
            if after is not None:
                q["after"] = after
            r = self.get("/exposures", token=token, params=q)
            assert_status(r, 200, f"GET /exposures {q}")
            page = r.body["exposures"]
            rows.extend(page)
            if not r.body.get("has_more") or not page:
                return rows
            last = page[-1]
            after = f"{last['deployment_id']}/{last['advisory_id']}"


def assert_status(r: Resp, code: int, msg: str = "") -> Resp:
    if r.status != code:
        raise AssertionError(f"{msg}: expected HTTP {code}, got {r.status}: {r.body}")
    return r


def assert_error(r: Resp, code: int, err: str, msg: str = "") -> Resp:
    assert_status(r, code, msg)
    e = r.body.get("error") if isinstance(r.body, dict) else None
    if not isinstance(e, dict) or e.get("code") != err or not isinstance(e.get("message"), str) or not e.get("message"):
        raise AssertionError(f"{msg}: expected error.code={err!r} with message, got {r.body!r}")
    return r


def small_fleet() -> dict:
    return {
        "feed_token": FEED_TOKEN,
        "scanner_token": SCANNER_TOKEN,
        "ops_token": OPS_TOKEN,
        "teams": [
            {"team_id": "t1", "token": TEAM_TOKENS["t1"]},
            {"team_id": "t2", "token": TEAM_TOKENS["t2"]},
        ],
        "deployments": [
            {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 1, 2, 3, 4, 5, 6]},
            {"deployment_id": "d2", "team_id": "t1", "criticality": 2, "windows": [0, 1, 2, 3, 4, 5, 6]},
            {"deployment_id": "d3", "team_id": "t2", "criticality": 1, "windows": [0, 1, 2, 3, 4, 5, 6]},
        ],
    }


def reset(c: Client, fleet: dict | None = None) -> None:
    r = c.req("POST", "/_test/reset", body=fleet or small_fleet(), timeout=10.0)
    assert_status(r, 204, "POST /_test/reset")


def wait_healthy(base_url: str, timeout: float = 60.0) -> None:
    c = Client(base_url, timeout=5.0)
    deadline = time.monotonic() + timeout
    while True:
        try:
            r = c.get("/health", timeout=2.0)
            if r.status == 200:
                return
        except Exception:
            pass
        if time.monotonic() >= deadline:
            raise AssertionError("service did not become healthy within 60s")
        time.sleep(0.25)


# --- Functional checks ----------------------------------------------------------------

def check_release_requires_validation_and_records(c: Client) -> dict:
    reset(c)
    # Default requires == []
    r0 = assert_status(c.post("/releases", FEED_TOKEN, {
        "ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0,
    }), 201, "default requires")
    assert r0.body["release"]["requires"] == [], r0.body

    # Forward reference (target not yet released) + original spelling preserved
    k = "rel-fwd-1"
    req_body = {
        "ecosystem": "heron", "package": "api", "version": "1.0", "day": 1,
        "requires": [
            {"package": "unreleased-dep", "range": {"introduced": "1.0.0", "fixed": "2.0"}},
            {"package": "other-dep", "range": {"introduced": None, "fixed": "3.0a1"}},
        ],
    }
    r1 = assert_status(c.post("/releases", FEED_TOKEN, req_body, key=k), 201, "forward requires")
    assert r1.body["release"]["requires"] == req_body["requires"], r1.body
    # Idempotency replay preserves requires verbatim
    r1_rep = assert_status(c.post("/releases", FEED_TOKEN, req_body, key=k), 201, "requires replay")
    assert r1_rep.body == r1.body, (r1_rep.body, r1.body)

    # Both bounds null is valid per spec §3 (matches all versions)
    r_any = assert_status(c.post("/releases", FEED_TOKEN, {
        "ecosystem": "wren", "package": "nb-ok", "version": "1.0.0", "day": 1,
        "requires": [{"package": "x", "range": {"introduced": None, "fixed": None}}],
    }), 201, "both bounds null valid per §3")
    assert r_any.body["release"]["requires"] == [{"package": "x", "range": {"introduced": None, "fixed": None}}]

    # Exactly 10 requirements allowed
    ten = [{"package": f"dep{i}", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}} for i in range(10)]
    r_ten = assert_status(c.post("/releases", FEED_TOKEN, {
        "ecosystem": "wren", "package": "big", "version": "1.0.0", "day": 1, "requires": ten,
    }), 201, "10 requires")
    assert len(r_ten.body["release"]["requires"]) == 10

    # Validation failures (all 422 validation_failed)
    bad_cases = [
        ("11 requires", {"ecosystem": "wren", "package": "too-many", "version": "1.0.0", "day": 1,
                         "requires": ten + [{"package": "dep10", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]}),
        ("self require", {"ecosystem": "wren", "package": "selfp", "version": "1.0.0", "day": 1,
                          "requires": [{"package": "selfp", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]}),
        ("dup target", {"ecosystem": "wren", "package": "dupp", "version": "1.0.0", "day": 1,
                        "requires": [{"package": "x", "range": {"introduced": "1.0.0", "fixed": None}},
                                     {"package": "x", "range": {"introduced": None, "fixed": "2.0.0"}}]}),
        ("non-list requires", {"ecosystem": "wren", "package": "badt", "version": "1.0.0", "day": 1, "requires": {}}),
        ("extra req field", {"ecosystem": "wren", "package": "extr", "version": "1.0.0", "day": 1,
                             "requires": [{"package": "x", "ecosystem": "wren", "range": {"introduced": "1.0.0", "fixed": None}}]}),
        ("inverted range", {"ecosystem": "wren", "package": "inv", "version": "1.0.0", "day": 1,
                            "requires": [{"package": "x", "range": {"introduced": "2.0.0", "fixed": "1.0.0"}}]}),
        ("equal bounds wren build", {"ecosystem": "wren", "package": "eqb", "version": "1.0.0", "day": 1,
                                     "requires": [{"package": "x", "range": {"introduced": "1.0.0+a", "fixed": "1.0.0+b"}}]}),
        ("wrong ecosystem version", {"ecosystem": "wren", "package": "weco", "version": "1.0.0", "day": 1,
                                     "requires": [{"package": "x", "range": {"introduced": "1!0.1", "fixed": None}}]}),
        ("overlong range bound", {"ecosystem": "wren", "package": "longb", "version": "1.0.0", "day": 1,
                                  "requires": [{"package": "x", "range": {"introduced": "1.0.0+" + "a" * 60, "fixed": None}}]}),
        ("empty package name", {"ecosystem": "wren", "package": "emp", "version": "1.0.0", "day": 1,
                                "requires": [{"package": "", "range": {"introduced": "1.0.0", "fixed": None}}]}),
    ]
    for label, payload in bad_cases:
        assert_error(c.post("/releases", FEED_TOKEN, payload), 422, "validation_failed", label)

    # Validation happens before stale_time and already_released
    assert_error(c.post("/releases", FEED_TOKEN, {
        "ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0,
        "requires": [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": None}}],
    }), 422, "validation_failed", "422 before stale_time/already_released")
    # Invalid release didn't poison state or advance day
    assert_status(c.get("/summary", token=OPS_TOKEN, params={"as_of": 1}), 200, "day still 1")
    return {"bad_cases_checked": len(bad_cases)}


def check_top_level_and_via(c: Client) -> dict:
    reset(c)
    rels = [
        # Diamond + chain + alt spelling in wren
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0},
        {"ecosystem": "wren", "package": "mid", "version": "1.0.0", "day": 0,
         "requires": [{"package": "libz", "range": {"introduced": "2.0.0", "fixed": None}},  # intentionally broken!
                      {"package": "missing", "range": {"introduced": "1.0.0", "fixed": None}}]},
        {"ecosystem": "wren", "package": "api", "version": "1.0.0", "day": 0,
         "requires": [{"package": "mid", "range": {"introduced": "1.0.0", "fixed": None}}]},
        {"ecosystem": "wren", "package": "worker", "version": "1.0.0", "day": 0,
         "requires": [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": None}},
                      {"package": "mid", "range": {"introduced": "1.0.0", "fixed": None}}]},
        # Pure cycle in wren: cyca <-> cycb -> no top-level reaches them
        {"ecosystem": "wren", "package": "cyca", "version": "1.0.0", "day": 0,
         "requires": [{"package": "cycb", "range": {"introduced": "1.0.0", "fixed": None}}]},
        {"ecosystem": "wren", "package": "cycb", "version": "1.0.0", "day": 0,
         "requires": [{"package": "cyca", "range": {"introduced": "1.0.0", "fixed": None}}]},
        # Cross-ecosystem same name `libz` in crane, `api` in crane does NOT depend on wren/libz
        {"ecosystem": "crane", "package": "libz", "version": "1.0", "day": 0},
        {"ecosystem": "crane", "package": "api", "version": "1.0", "day": 0,
         "requires": [{"package": "mid", "range": {"introduced": "1.0", "fixed": None}}]},
    ]
    for r in rels:
        assert_status(c.post("/releases", FEED_TOKEN, r), 201)

    for aid, eco, pkg, fixed in [
        ("A-Z", "wren", "libz", "2.0.0"),
        ("A-MID", "wren", "mid", "2.0.0"),
        ("A-API", "wren", "api", "2.0.0"),
        ("A-CYC", "wren", "cyca", "2.0.0"),
        ("A-CZ", "crane", "libz", "2.0"),
    ]:
        assert_status(c.post("/advisories", FEED_TOKEN, {
            "advisory_id": aid, "ecosystem": eco, "package": pkg,
            "ranges": [{"introduced": None, "fixed": fixed}],
            "severity": 80, "likelihood": 100, "day": 0,
        }), 201)

    # d1 runs full wren graph (using alt spelling mid 1.0.0+b7) + crane libz/api
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {
        "day": 0,
        "packages": [
            {"ecosystem": "crane", "package": "api", "version": "1.0"},
            {"ecosystem": "crane", "package": "libz", "version": "1.0-0"},
            {"ecosystem": "wren", "package": "api", "version": "1.0.0+x"},
            {"ecosystem": "wren", "package": "cyca", "version": "1.0.0"},
            {"ecosystem": "wren", "package": "cycb", "version": "1.0.0"},
            {"ecosystem": "wren", "package": "libz", "version": "1.0.0+y"},
            {"ecosystem": "wren", "package": "mid", "version": "1.0.0+b7"},
            {"ecosystem": "wren", "package": "worker", "version": "1.0.0"},
        ],
    }), 200)
    exps = {e["advisory_id"]: e for e in c.get_all_exposures(OPS_TOKEN)}
    assert exps["A-Z"]["via"] == ["api", "worker"], exps["A-Z"]
    assert exps["A-MID"]["via"] == ["api", "worker"], exps["A-MID"]
    assert exps["A-API"]["via"] == ["api"], exps["A-API"]
    assert exps["A-CYC"]["via"] == [], exps["A-CYC"]
    assert exps["A-CZ"]["via"] == ["libz"], exps["A-CZ"]
    # d2 only runs cyca and libz (without cycb or api/worker) -> both top-level
    assert_status(c.post("/deployments/d2/scans", SCANNER_TOKEN, {
        "day": 0,
        "packages": [
            {"ecosystem": "wren", "package": "cyca", "version": "1.0.0"},
            {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
        ],
    }), 200)
    exps2 = {(e["deployment_id"], e["advisory_id"]): e["via"] for e in c.get_all_exposures(OPS_TOKEN, deployment_id="d2")}
    assert exps2 == {("d2", "A-CYC"): ["cyca"], ("d2", "A-Z"): ["libz"]}, exps2
    return {"checked": True}


def check_plan_rule3_compatibility(c: Client) -> dict:
    reset(c)
    rels = [
        # d1: api 1.0 requires libz <2.0; libz 1.1 & 2.0 released -> must pick libz 1.1 (not 2.0)
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0},
        {"ecosystem": "wren", "package": "libz", "version": "1.1.0", "day": 0},
        {"ecosystem": "wren", "package": "libz", "version": "2.0.0", "day": 0},
        {"ecosystem": "wren", "package": "api", "version": "1.0.0", "day": 0,
         "requires": [{"package": "libz", "range": {"introduced": None, "fixed": "2.0.0"}}]},
        # d2: broken requirement between unrelated pkg `bad` and `other` must NOT block `solo` upgrade
        {"ecosystem": "wren", "package": "other", "version": "1.0.0", "day": 0},
        {"ecosystem": "wren", "package": "bad", "version": "1.0.0", "day": 0,
         "requires": [{"package": "other", "range": {"introduced": "9.0.0", "fixed": None}}]},
        {"ecosystem": "wren", "package": "solo", "version": "1.0.0", "day": 0},
        {"ecosystem": "wren", "package": "solo", "version": "1.1.0", "day": 0},
        # d3: moving a package whose NEW release has an unsatisfied requirement must be blocked
        {"ecosystem": "wren", "package": "needs-miss", "version": "1.0.0", "day": 0},
        {"ecosystem": "wren", "package": "needs-miss", "version": "2.0.0", "day": 0,
         "requires": [{"package": "absent", "range": {"introduced": "1.0.0", "fixed": None}}]},
    ]
    for r in rels:
        assert_status(c.post("/releases", FEED_TOKEN, r), 201)
    for aid, pkg, fixed, sev in [
        ("A1", "libz", "1.1.0", 90),
        ("A2", "solo", "1.1.0", 80),
        ("A3", "needs-miss", "2.0.0", 99),
    ]:
        assert_status(c.post("/advisories", FEED_TOKEN, {
            "advisory_id": aid, "ecosystem": "wren", "package": pkg,
            "ranges": [{"introduced": None, "fixed": fixed}],
            "severity": sev, "likelihood": 100, "day": 0,
        }), 201)

    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 0, "packages": [
        {"ecosystem": "wren", "package": "api", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
    ]}), 200)
    assert_status(c.post("/deployments/d2/scans", SCANNER_TOKEN, {"day": 0, "packages": [
        {"ecosystem": "wren", "package": "bad", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "other", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "solo", "version": "1.0.0"},
    ]}), 200)
    assert_status(c.post("/deployments/d3/scans", SCANNER_TOKEN, {"day": 0, "packages": [
        {"ecosystem": "wren", "package": "needs-miss", "version": "1.0.0"},
    ]}), 200)

    p = assert_status(c.post("/plans", OPS_TOKEN, {"day": 0, "slots": 5}), 201).body["plan"]
    got = {(u["deployment_id"], u["package"]): u["version"] for u in p["upgrades"]}
    assert got.get(("d1", "libz")) == "1.1.0", got
    assert got.get(("d2", "solo")) == "1.1.0", got
    assert ("d3", "needs-miss") not in got, f"must not upgrade to release requiring missing pkg: {got}"
    assert slot_cost(p["upgrades"]) == 2, p["upgrades"]
    return {"upgrades": p["upgrades"]}


def check_plan_rule4_bundle_closure(c: Client) -> dict:
    # Part A: exact spec bundle example (3 slots closes with libz 1.1.0, api 2.0.0, worker 2.0.0; 2 slots leaves open)
    reset(c)
    for r in [
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0},
        {"ecosystem": "wren", "package": "libz", "version": "1.1.0", "day": 0},
        {"ecosystem": "wren", "package": "libz", "version": "2.0.0", "day": 0},
        {"ecosystem": "wren", "package": "api", "version": "1.0.0", "day": 0,
         "requires": [{"package": "libz", "range": {"introduced": None, "fixed": "1.1.0"}}]},
        {"ecosystem": "wren", "package": "api", "version": "2.0.0", "day": 0,
         "requires": [{"package": "libz", "range": {"introduced": "1.1.0", "fixed": None}}]},
        {"ecosystem": "wren", "package": "worker", "version": "1.0.0", "day": 0,
         "requires": [{"package": "libz", "range": {"introduced": None, "fixed": "1.1.0"}}]},
        {"ecosystem": "wren", "package": "worker", "version": "2.0.0", "day": 0,
         "requires": [{"package": "libz", "range": {"introduced": "1.1.0", "fixed": "2.0.0"}}]},
    ]:
        assert_status(c.post("/releases", FEED_TOKEN, r), 201)
    assert_status(c.post("/advisories", FEED_TOKEN, {
        "advisory_id": "B1", "ecosystem": "wren", "package": "libz",
        "ranges": [{"introduced": None, "fixed": "1.1.0"}], "severity": 90, "likelihood": 100, "day": 0,
    }), 201)
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 0, "packages": [
        {"ecosystem": "wren", "package": "api", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "worker", "version": "1.0.0"},
    ]}), 200)
    # 2 slots: no bundle fits -> must be empty
    p2 = assert_status(c.post("/plans", OPS_TOKEN, {"day": 0, "slots": 2}), 201).body["plan"]
    assert p2["upgrades"] == [], f"2 slots cannot fit 3-pkg bundle: {p2}"
    # 3 slots: must close with libz 1.1.0 + api 2.0.0 + worker 2.0.0
    p3 = assert_status(c.post("/plans", OPS_TOKEN, {"day": 1, "slots": 3}), 201).body["plan"]
    got3 = {(u["deployment_id"], u["package"]): u["version"] for u in p3["upgrades"]}
    assert got3 == {("d1", "libz"): "1.1.0", ("d1", "api"): "2.0.0", ("d1", "worker"): "2.0.0"}, got3
    # Plan must not mutate running packages
    d1 = assert_status(c.get("/deployments/d1", token=OPS_TOKEN), 200).body["deployment"]
    assert {p["package"]: p["version"] for p in d1["packages"]} == {
        "api": "1.0.0", "libz": "1.0.0", "worker": "1.0.0",
    }

    # Part B: shared slots across d1 and d2 allow the same 3-pkg bundle on BOTH deployments in only 3 slots!
    assert_status(c.post("/deployments/d2/scans", SCANNER_TOKEN, {"day": 2, "packages": [
        {"ecosystem": "wren", "package": "api", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "worker", "version": "1.0.0"},
    ]}), 200)
    # Freeze d1 on day 3 -> only d2 upgrades
    assert_status(c.post("/freezes", OPS_TOKEN, {"deployment_id": "d1", "from": 3, "until": 3, "day": 2}), 201)
    pf = assert_status(c.post("/plans", OPS_TOKEN, {"day": 3, "slots": 3}), 201).body["plan"]
    assert {u["deployment_id"] for u in pf["upgrades"]} == {"d2"}, pf
    assert slot_cost(pf["upgrades"]) == 3, pf
    # Yank worker 2.0.0 -> on day 4, neither deployment can close B1 with a valid bundle!
    assert_status(c.post("/yanks", FEED_TOKEN, {"ecosystem": "wren", "package": "worker", "version": "2.0.0+x", "day": 4}), 200)
    py = assert_status(c.post("/plans", OPS_TOKEN, {"day": 4, "slots": 5}), 201).body["plan"]
    assert py["upgrades"] == [], f"yanked worker 2.0.0 must block bundle: {py}"

    # Part C: multi-hop chain (app -> mid -> core) + cycle (p <-> q)
    reset(c)
    for r in [
        {"ecosystem": "heron", "package": "core", "version": "1.0", "day": 0},
        {"ecosystem": "heron", "package": "core", "version": "2.0", "day": 0},
        {"ecosystem": "heron", "package": "mid", "version": "1.0", "day": 0,
         "requires": [{"package": "core", "range": {"introduced": None, "fixed": "2.0"}}]},
        {"ecosystem": "heron", "package": "mid", "version": "2.0", "day": 0,
         "requires": [{"package": "core", "range": {"introduced": "2.0", "fixed": None}}]},
        {"ecosystem": "heron", "package": "app", "version": "1.0", "day": 0,
         "requires": [{"package": "mid", "range": {"introduced": None, "fixed": "2.0"}}]},
        {"ecosystem": "heron", "package": "app", "version": "2.0", "day": 0,
         "requires": [{"package": "mid", "range": {"introduced": "2.0", "fixed": None}}]},
        # Mutual cycle p <-> q
        {"ecosystem": "heron", "package": "p", "version": "1.0", "day": 0,
         "requires": [{"package": "q", "range": {"introduced": None, "fixed": "2.0"}}]},
        {"ecosystem": "heron", "package": "p", "version": "2.0", "day": 0,
         "requires": [{"package": "q", "range": {"introduced": "2.0", "fixed": None}}]},
        {"ecosystem": "heron", "package": "q", "version": "1.0", "day": 0,
         "requires": [{"package": "p", "range": {"introduced": None, "fixed": "2.0"}}]},
        {"ecosystem": "heron", "package": "q", "version": "2.0", "day": 0,
         "requires": [{"package": "p", "range": {"introduced": "2.0", "fixed": None}}]},
    ]:
        assert_status(c.post("/releases", FEED_TOKEN, r), 201)
    assert_status(c.post("/advisories", FEED_TOKEN, {
        "advisory_id": "C1", "ecosystem": "heron", "package": "core",
        "ranges": [{"introduced": None, "fixed": "2.0"}], "severity": 80, "likelihood": 100, "day": 0,
    }), 201)
    assert_status(c.post("/advisories", FEED_TOKEN, {
        "advisory_id": "C2", "ecosystem": "heron", "package": "p",
        "ranges": [{"introduced": None, "fixed": "2.0"}], "severity": 95, "likelihood": 100, "day": 0,
    }), 201)
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 0, "packages": [
        {"ecosystem": "heron", "package": "app", "version": "1.0"},
        {"ecosystem": "heron", "package": "core", "version": "1.0"},
        {"ecosystem": "heron", "package": "mid", "version": "1.0"},
        {"ecosystem": "heron", "package": "p", "version": "1.0"},
        {"ecosystem": "heron", "package": "q", "version": "1.0"},
    ]}), 200)
    pc = assert_status(c.post("/plans", OPS_TOKEN, {"day": 0, "slots": 5}), 201).body["plan"]
    gotc = {u["package"]: u["version"] for u in pc["upgrades"]}
    assert gotc == {"core": "2.0", "mid": "2.0", "app": "2.0", "p": "2.0", "q": "2.0"}, gotc
    return {"chain_and_cycle": gotc}


def check_as_of_history_and_check_order(c: Client) -> dict:
    reset(c)
    # Day 0: releases only, no scan yet
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0}), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": "libz", "version": "1.1.0", "day": 0}), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": "api", "version": "1.0.0", "day": 0,
        "requires": [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]}), 201)
    # Day 1: scan d1 (libz only, top-level) + advisory A1 (severity 90 -> fix_by = 8)
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 1, "packages": [
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0+old"},
    ]}), 200)
    assert_status(c.post("/advisories", FEED_TOKEN, {
        "advisory_id": "A1", "ecosystem": "wren", "package": "libz",
        "ranges": [{"introduced": None, "fixed": "1.1.0"}], "severity": 90, "likelihood": 100, "day": 1,
    }), 201)
    # Day 3: scan d1 adds api (via changes from ["libz"] -> ["api"])
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 3, "packages": [
        {"ecosystem": "wren", "package": "api", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0+new"},
    ]}), 200)
    # Day 5: criticality change on d1 to 5, windows to [1, 3]
    assert_status(c.post("/deployments/d1/changes", OPS_TOKEN, {"criticality": 5, "windows": [1, 3], "day": 5}), 200)
    # Day 6: exploit flag on A1
    assert_status(c.post("/advisories/A1/exploited", FEED_TOKEN, {"day": 6}), 200)
    # Day 10: remediation scan closes A1 (fix_by was 8, so days 9 is overdue before close)
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 10, "packages": [
        {"ecosystem": "wren", "package": "api", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "libz", "version": "1.1.0"},
    ]}), 200)

    # Day 0: pre-scan -> last_scan_day null, packages [], no exposures
    d0 = assert_status(c.get("/deployments/d1", token=OPS_TOKEN, params={"as_of": 0}), 200).body["deployment"]
    assert d0["last_scan_day"] is None and d0["packages"] == [] and d0["criticality"] == 3, d0
    assert c.get_all_exposures(OPS_TOKEN, as_of=0) == []
    s0 = assert_status(c.get("/summary", token=OPS_TOKEN, params={"as_of": 0}), 200).body
    assert (s0["day"], s0["open_exposures"], s0["risk"]) == (0, 0, 0), s0

    # Day 2: libz 1.0.0+old, via=["libz"], crit=3, not exploited, not overdue
    e2 = c.get_all_exposures(OPS_TOKEN, as_of=2)
    assert len(e2) == 1 and e2[0]["version"] == "1.0.0+old" and e2[0]["via"] == ["libz"]
    assert e2[0]["exploited"] is False and e2[0]["overdue"] is False and e2[0]["fix_by"] == 8
    s2 = assert_status(c.get("/summary", token=OPS_TOKEN, params={"as_of": 2}), 200).body
    assert s2 == {"day": 2, "open_exposures": 1, "overdue": 0, "exploited_open": 0, "risk": 90 * 3}, s2
    d2 = assert_status(c.get("/deployments/d1", token=OPS_TOKEN, params={"as_of": 2}), 200).body["deployment"]
    assert d2["last_scan_day"] == 1 and d2["criticality"] == 3 and d2["windows"] == [0, 1, 2, 3, 4, 5, 6], d2

    # Day 4: libz 1.0.0+new, via=["api"], crit=3
    e4 = c.get_all_exposures(OPS_TOKEN, as_of=4)
    assert e4[0]["version"] == "1.0.0+new" and e4[0]["via"] == ["api"]

    # Day 6: crit=5, exploited=True, overdue=False
    s6 = assert_status(c.get("/summary", token=OPS_TOKEN, params={"as_of": 6}), 200).body
    assert s6 == {"day": 6, "open_exposures": 1, "overdue": 0, "exploited_open": 1, "risk": 90 * 5 * 10}, s6

    # Day 9: crit=5, exploited=True, overdue=True (9 > 8)
    e9 = c.get_all_exposures(OPS_TOKEN, as_of=9)
    assert e9[0]["exploited"] is True and e9[0]["overdue"] is True
    s9 = assert_status(c.get("/summary", token=OPS_TOKEN, params={"as_of": 9}), 200).body
    assert s9 == {"day": 9, "open_exposures": 1, "overdue": 1, "exploited_open": 1, "risk": 90 * 5 * 10 * 5}, s9
    # Filters & RBAC with as_of
    assert len(c.get_all_exposures(TEAM_TOKENS["t1"], as_of=9, ecosystem="wren", deployment_id="d1")) == 1
    assert c.get_all_exposures(TEAM_TOKENS["t1"], as_of=9, ecosystem="heron") == []
    assert c.get_all_exposures(TEAM_TOKENS["t2"], as_of=9) == []
    assert_error(c.get("/deployments/d1", token=TEAM_TOKENS["t2"], params={"as_of": 9}), 404, "not_found")
    assert_error(c.get("/deployments/unknown", token=OPS_TOKEN, params={"as_of": 9}), 404, "not_found")

    # Day 10: closed
    assert c.get_all_exposures(OPS_TOKEN, as_of=10) == []
    s10 = assert_status(c.get("/summary", token=OPS_TOKEN, params={"as_of": 10}), 200).body
    assert s10 == {"day": 10, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}, s10

    # Invalid as_of values -> 422 on all 3 endpoints
    for bad in ("-1", "11", "1.5", "abc", "", "true"):
        for path in ("/exposures", "/summary", "/deployments/d1"):
            assert_error(c.get(path, token=OPS_TOKEN, params={"as_of": bad}), 422, "validation_failed", f"{path} as_of={bad!r}")

    # Check order on GET /exposures: limit & after checked before as_of
    assert_error(c.get("/exposures", token=OPS_TOKEN, params={"limit": "0", "as_of": "999"}), 422, "validation_failed", "limit before as_of")
    assert_error(c.get("/exposures", token=OPS_TOKEN, params={"after": "not-valid-cursor!!!", "as_of": "999"}), 422, "validation_failed", "after before as_of")
    return {"checked": True}


def check_export_import_stage3(c: Client) -> dict:
    reset(c)
    k = "s3-exp-k1"
    assert_status(c.post("/releases", FEED_TOKEN, {
        "ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0,
    }), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {
        "ecosystem": "wren", "package": "api", "version": "1.0.0", "day": 0,
        "requires": [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
    }, key=k), 201)
    assert_status(c.post("/advisories", FEED_TOKEN, {
        "advisory_id": "E1", "ecosystem": "wren", "package": "libz",
        "ranges": [{"introduced": None, "fixed": "2.0.0"}], "severity": 80, "likelihood": 500, "day": 1,
    }), 201)
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 1, "packages": [
        {"ecosystem": "wren", "package": "api", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
    ]}), 200)
    assert_status(c.post("/yanks", FEED_TOKEN, {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 2}), 200)
    assert_status(c.post("/freezes", OPS_TOKEN, {"deployment_id": "d1", "from": 3, "until": 4, "day": 2}), 201)
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 3, "packages": []}), 200)

    exp = assert_status(c.get("/_test/export", timeout=10.0), 200, "export").body
    reset(c)
    assert_status(c.req("POST", "/_test/import", body=exp, timeout=10.0), 204, "import")

    # Historical as_of, via, last_scan_day, yank, and idempotency preserved
    e1 = c.get_all_exposures(OPS_TOKEN, as_of=1)
    assert len(e1) == 1 and e1[0]["via"] == ["api"], e1
    d0 = assert_status(c.get("/deployments/d1", token=OPS_TOKEN, params={"as_of": 0}), 200).body["deployment"]
    assert d0["last_scan_day"] is None, d0
    d1 = assert_status(c.get("/deployments/d1", token=OPS_TOKEN, params={"as_of": 1}), 200).body["deployment"]
    assert d1["last_scan_day"] == 1, d1
    assert c.get_all_exposures(OPS_TOKEN, as_of=3) == []
    assert_error(c.post("/yanks", FEED_TOKEN, {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 3}), 409, "already_yanked")
    r_rep = assert_status(c.post("/releases", FEED_TOKEN, {
        "ecosystem": "wren", "package": "api", "version": "1.0.0", "day": 0,
        "requires": [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
    }, key=k), 201, "idempotency replay after import")
    assert r_rep.body["release"]["requires"][0]["package"] == "libz"
    return {"checked": True}


def check_upgrade_from_stage2_export(c: Client, prev_url: str | None) -> dict:
    if not prev_url:
        raise RuntimeError("--previous-base-url required for upgrade mode")
    prev = Client(prev_url, timeout=10.0)
    reset(prev)
    k = "s2-up-rel"
    r_orig = assert_status(prev.post("/releases", FEED_TOKEN, {
        "ecosystem": "heron", "package": "libz", "version": "1.0", "day": 0,
    }, key=k), 201, "s2 release")
    assert_status(prev.post("/releases", FEED_TOKEN, {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 0}), 201)
    assert_status(prev.post("/advisories", FEED_TOKEN, {
        "advisory_id": "U1", "ecosystem": "heron", "package": "libz",
        "ranges": [{"introduced": None, "fixed": "2.0"}], "severity": 80, "likelihood": 200, "day": 1,
    }), 201)
    assert_status(prev.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 2, "packages": [
        {"ecosystem": "heron", "package": "libz", "version": "1.0.0"},
    ]}), 200)
    assert_status(prev.post("/yanks", FEED_TOKEN, {"ecosystem": "heron", "package": "libz", "version": "1.0", "day": 3}), 200)
    doc = assert_status(prev.get("/_test/export", timeout=10.0), 200, "s2 export").body

    assert_status(c.req("POST", "/_test/import", body=doc, timeout=10.0), 204, "import s2 export into s3")

    # as_of floor: < 3 must be 422 validation_failed, == 3 must succeed
    for path in ("/exposures", "/summary", "/deployments/d1"):
        assert_error(c.get(path, token=OPS_TOKEN, params={"as_of": 2}), 422, "validation_failed", f"{path} below s2 floor")
        assert_status(c.get(path, token=OPS_TOKEN, params={"as_of": 3}), 200, f"{path} at s2 floor")

    # Exposure kept ecosystem, gained via=["libz"]
    exps = c.get_all_exposures(OPS_TOKEN)
    assert len(exps) == 1 and exps[0]["ecosystem"] == "heron" and exps[0]["via"] == ["libz"], exps

    # Pre-export idempotent replay exact
    r_rep = assert_status(c.post("/releases", FEED_TOKEN, {
        "ecosystem": "heron", "package": "libz", "version": "1.0", "day": 0,
    }, key=k), 201, "s2 idempotency replay in s3")
    assert r_rep.body == r_orig.body, (r_rep.body, r_orig.body)

    # Quarter continues with Stage 3 requires
    r_new = assert_status(c.post("/releases", FEED_TOKEN, {
        "ecosystem": "heron", "package": "api", "version": "1.0", "day": 4,
        "requires": [{"package": "libz", "range": {"introduced": "2.0", "fixed": None}}],
    }), 201)
    assert r_new.body["release"]["requires"][0]["package"] == "libz"
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 4, "packages": [
        {"ecosystem": "heron", "package": "api", "version": "1.0"},
        {"ecosystem": "heron", "package": "libz", "version": "1.0"},
    ]}), 200)
    assert c.get_all_exposures(OPS_TOKEN, as_of=4)[0]["via"] == ["api"]
    # as_of=3 still valid; as_of=2 still rejected
    assert_status(c.get("/summary", token=OPS_TOKEN, params={"as_of": 3}), 200)
    assert_error(c.get("/summary", token=OPS_TOKEN, params={"as_of": 2}), 422, "validation_failed")
    return {"floor_day": 3, "checked": True}


def check_concurrency_50_stage3(c: Client) -> dict:
    reset(c)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": "base", "version": "1.0.0", "day": 0}), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": "base", "version": "2.0.0", "day": 0}), 201)
    assert_status(c.post("/advisories", FEED_TOKEN, {
        "advisory_id": "CONC", "ecosystem": "wren", "package": "base",
        "ranges": [{"introduced": None, "fixed": "2.0.0"}], "severity": 80, "likelihood": 100, "day": 0,
    }), 201)
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 0, "packages": [
        {"ecosystem": "wren", "package": "base", "version": "1.0.0"},
    ]}), 200)

    def task(i: int) -> tuple[str, int]:
        if i < 15:
            r = c.post("/releases", FEED_TOKEN, {
                "ecosystem": "wren", "package": f"svc{i}", "version": "1.0.0", "day": 1,
                "requires": [{"package": "base", "range": {"introduced": "1.0.0", "fixed": None}}],
            }, key=f"c-rel-{i}")
            return ("rel", r.status)
        if i < 25:
            r = c.post("/releases", FEED_TOKEN, {
                "ecosystem": "wren", "package": "race", "version": "1.0.0", "day": 1,
            }, key="c-race")
            return ("race", r.status)
        if i < 35:
            r = c.get("/exposures", token=OPS_TOKEN, params={"as_of": 0})
            return ("as_of_exp", r.status)
        if i < 42:
            r = c.get("/summary", token=OPS_TOKEN, params={"as_of": 0})
            return ("as_of_sum", r.status)
        if i < 47:
            r = c.post("/freezes", OPS_TOKEN, {"deployment_id": "d2", "from": 2, "until": 2, "day": 1}, key=f"c-frz-{i}")
            return ("frz", r.status)
        r = c.post("/plans", OPS_TOKEN, {"day": 1, "slots": 1}, key=f"c-plan-{i}")
        err_code = r.body.get("error", {}).get("code") if isinstance(r.body, dict) and isinstance(r.body.get("error"), dict) else None
        return ("plan", r.status, err_code)

    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as ex:
        results = list(ex.map(task, range(50)))
    plans = [x for x in results if x[0] == "plan"]
    assert sorted((x[1], x[2]) for x in plans) == [(201, None), (409, "already_planned"), (409, "already_planned")], plans
    bad = [x for x in results if x[0] != "plan" and x[1] not in (200, 201)]
    assert not bad, f"unexpected concurrency statuses: {bad}"
    return {"requests": len(results), "ok": True}


def check_durability_sigkill_stage3(c: Client, restart_cmd: str | None) -> dict:
    if not restart_cmd:
        raise RuntimeError("--restart-cmd required for durability mode")
    reset(c)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0}), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": "wren", "package": "libz", "version": "1.1.0", "day": 0}), 201)
    k = "dur-req-1"
    r_api = assert_status(c.post("/releases", FEED_TOKEN, {
        "ecosystem": "wren", "package": "api", "version": "1.0.0", "day": 0,
        "requires": [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
    }, key=k), 201)
    assert_status(c.post("/advisories", FEED_TOKEN, {
        "advisory_id": "D1", "ecosystem": "wren", "package": "libz",
        "ranges": [{"introduced": None, "fixed": "1.1.0"}], "severity": 90, "likelihood": 100, "day": 0,
    }), 201)
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 0, "packages": [
        {"ecosystem": "wren", "package": "api", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
    ]}), 200)
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 2, "packages": [
        {"ecosystem": "wren", "package": "api", "version": "1.0.0"},
        {"ecosystem": "wren", "package": "libz", "version": "1.1.0"},
    ]}), 200)

    subprocess.run(shlex.split(restart_cmd), check=True, timeout=30)
    wait_healthy(c.base_url)

    e0 = c.get_all_exposures(OPS_TOKEN, as_of=0)
    assert len(e0) == 1 and e0[0]["via"] == ["api"], e0
    assert c.get_all_exposures(OPS_TOKEN, as_of=2) == []
    d0 = assert_status(c.get("/deployments/d1", token=OPS_TOKEN, params={"as_of": 0}), 200).body["deployment"]
    assert d0["last_scan_day"] == 0, d0
    r_rep = assert_status(c.post("/releases", FEED_TOKEN, {
        "ecosystem": "wren", "package": "api", "version": "1.0.0", "day": 0,
        "requires": [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
    }, key=k), 201)
    assert r_rep.body == r_api.body, (r_rep.body, r_api.body)
    return {"restarted": True}


# --- Max-volume 180-day Stage 3 simulation & timing -----------------------------------

def _version_for(eco: str, major: int, minor: int) -> str:
    if eco == "plain":
        return f"{major}.{minor}.0"
    if eco == "wren":
        return f"{major}.{minor}.0"
    if eco == "heron":
        return f"{major}.{minor}"
    return f"{major}.{minor}-1"


def check_volume_180d_stage3_and_timing(c: Client) -> dict:
    seed = 20261223
    rng = random.Random(seed)
    n_teams = 20
    n_deps = 300
    n_days = 180
    teams = [{"team_id": f"t{i:02d}", "token": f"s3-vol-t{i:02d}"} for i in range(n_teams)]
    deps = []
    for i in range(n_deps):
        deps.append({
            "deployment_id": f"d{i:03d}",
            "team_id": teams[i % n_teams]["team_id"],
            "criticality": rng.randint(1, 5),
            "windows": sorted(rng.sample(range(7), rng.randint(2, 4))),
        })
    reset(c, {
        "feed_token": FEED_TOKEN, "scanner_token": SCANNER_TOKEN, "ops_token": OPS_TOKEN,
        "teams": teams, "deployments": deps,
    })

    # 100 unique packages: 88 general across 4 ecosystems + 4 bundle waves x 3 wren packages
    pkg_keys: list[tuple[str, str]] = []
    for eco in ECOSYSTEMS:
        for i in range(22):
            pkg_keys.append((eco, f"p{eco[0]}{i:02d}"))
    bundles = []
    for w in range(4):
        lib, api, wrk = f"blib{w}", f"bapi{w}", f"bwrk{w}"
        pkg_keys.extend([("wren", lib), ("wren", api), ("wren", wrk)])
        bundles.append((w, 10 + w * 25, lib, api, wrk))
    assert len(set(pkg_keys)) == 100

    # Simple acyclic deps within each ecosystem for general packages
    gen_deps: dict[tuple[str, str], list[str]] = {}
    for eco in ECOSYSTEMS:
        names = [p for e, p in pkg_keys if e == eco and not p.startswith("b")]
        for i, name in enumerate(names):
            peers = names[:i]
            k_dep = 0 if not peers or rng.random() < 0.55 else rng.randint(1, min(2, len(peers)))
            gen_deps[(eco, name)] = sorted(rng.sample(peers, k_dep))

    hist: dict[tuple[str, str], list[str]] = {}
    wants: dict[tuple[str, str, str], list[tuple[str, dict]]] = {}
    yanked: set[tuple[str, str, tuple]] = set()
    freezes: dict[str, list[tuple[int, int]]] = {}
    advs: list[dict] = []
    exploited: dict[str, int] = {}
    running: dict[str, dict[tuple[str, str], str]] = {d["deployment_id"]: {} for d in deps}

    timings: list[dict] = []
    per_ep_max: dict[str, float] = {}
    total_releases = 0
    total_yanks = 0
    total_freezes = 0
    loss = 0

    cur_day = -1
    def rec(label: str, method: str, path: str, r: Resp) -> Resp:
        timings.append({"day": cur_day, "label": label, "method": method, "path": path, "status": r.status, "ms": round(r.ms, 3)})
        if r.ms > per_ep_max.get(label, 0.0):
            per_ep_max[label] = r.ms
        return r

    def add_release(eco: str, pkg: str, ver: str, day: int, reqs: list[dict]) -> None:
        nonlocal total_releases
        r = rec("POST /releases", "POST", "/releases",
                c.post("/releases", FEED_TOKEN, {"ecosystem": eco, "package": pkg, "version": ver, "day": day, "requires": reqs}))
        assert_status(r, 201, f"release {eco}/{pkg}@{ver}")
        hist.setdefault((eco, pkg), []).append(ver)
        wants[(eco, pkg, ver)] = [(x["package"], x["range"]) for x in reqs]
        total_releases += 1

    # Day 0 initial releases for general packages
    for eco, pkg in pkg_keys:
        if pkg.startswith("b"):
            continue
        v0 = _version_for(eco, 1, 0)
        reqs = [{"package": dp, "range": {"introduced": _version_for(eco, 1, 0), "fixed": None}} for dp in gen_deps[(eco, pkg)]]
        add_release(eco, pkg, v0, 0, reqs)

    # Initial scans (up to 28 pkgs/deployment)
    gen_pkgs = [(e, p) for e, p in pkg_keys if not p.startswith("b")]
    for d in deps:
        did = d["deployment_id"]
        chosen = rng.sample(gen_pkgs, rng.randint(10, 22))
        pkg_map = {k: hist[k][0] for k in chosen}
        running[did] = pkg_map
        payload = [{"ecosystem": e, "package": p, "version": v} for (e, p), v in sorted(pkg_map.items())]
        r = rec("POST /deployments/{id}/scans", "POST", f"/deployments/{did}/scans",
                c.post(f"/deployments/{did}/scans", SCANNER_TOKEN, {"day": 0, "packages": payload}))
        assert_status(r, 200)

    bundle_map = {b[1]: b for b in bundles}
    dep_by_id = {d["deployment_id"]: d for d in deps}

    def broken(did: str, upgrades: list[dict]) -> bool:
        cur = dict(running[did])
        moved = set()
        for u in upgrades:
            if u["deployment_id"] == did:
                k = (u["ecosystem"], u["package"])
                cur[k] = u["version"]
                moved.add(k)
        for (eco, pkg), ver in cur.items():
            req_list = wants.get((eco, pkg, ver), [])
            for dp, rng_d in req_list:
                dk = (eco, dp)
                if (eco, pkg) in moved or dk in moved:
                    dv = cur.get(dk)
                    if dv is None or not in_range(eco, dv, rng_d):
                        return True
        return False

    for day in range(n_days):
        cur_day = day
        # Bundle wave start
        if day in bundle_map:
            w, _, lib, api, wrk = bundle_map[day]
            add_release("wren", lib, "1.0.0", day, [])
            add_release("wren", lib, "1.1.0", day, [])
            add_release("wren", lib, "2.0.0", day, [])
            add_release("wren", api, "1.0.0", day, [{"package": lib, "range": {"introduced": None, "fixed": "1.1.0"}}])
            add_release("wren", api, "2.0.0", day, [{"package": lib, "range": {"introduced": "1.1.0", "fixed": None}}])
            add_release("wren", wrk, "1.0.0", day, [{"package": lib, "range": {"introduced": None, "fixed": "1.1.0"}}])
            add_release("wren", wrk, "2.0.0", day, [{"package": lib, "range": {"introduced": "1.1.0", "fixed": "2.0.0"}}])
            aid = f"BADV-{w}"
            ad = {"advisory_id": aid, "ecosystem": "wren", "package": lib,
                  "ranges": [{"introduced": None, "fixed": "1.1.0"}],
                  "severity": 92, "likelihood": 900, "day": day}
            r = rec("POST /advisories", "POST", "/advisories", c.post("/advisories", FEED_TOKEN, ad))
            assert_status(r, 201)
            advs.append(ad)
            cohort = deps[w * 20:(w + 1) * 20]
            for d in cohort:
                did = d["deployment_id"]
                running[did][("wren", lib)] = "1.0.0"
                running[did][("wren", api)] = "1.0.0"
                running[did][("wren", wrk)] = "1.0.0"
                if len(running[did]) <= 30:
                    payload = [{"ecosystem": e, "package": p, "version": v} for (e, p), v in sorted(running[did].items())]
                    r = rec("POST /deployments/{id}/scans", "POST", f"/deployments/{did}/scans",
                            c.post(f"/deployments/{did}/scans", SCANNER_TOKEN, {"day": day, "packages": payload}))
                    assert_status(r, 200)

        # Occasional general releases (budget <= 3,000 total)
        if day > 0 and total_releases < 2900:
            for _ in range(rng.randint(8, 12)):
                eco, pkg = rng.choice(gen_pkgs)
                idx = len(hist[(eco, pkg)])
                ver = _version_for(eco, 1, idx)
                reqs = [{"package": dp, "range": {"introduced": _version_for(eco, 1, 0), "fixed": None}} for dp in gen_deps[(eco, pkg)]]
                add_release(eco, pkg, ver, day, reqs)

        # Advisories (up to 600)
        if len(advs) < 600:
            for _ in range(min(3, 600 - len(advs))):
                eco, pkg = rng.choice(gen_pkgs)
                h = hist[(eco, pkg)]
                fixed = h[-1] if len(h) > 1 else _version_for(eco, 1, 1)
                aid = f"VA{len(advs):04d}"
                ad = {
                    "advisory_id": aid, "ecosystem": eco, "package": pkg,
                    "ranges": [{"introduced": None, "fixed": fixed}],
                    "severity": rng.choice([30, 55, 78, 95]),
                    "likelihood": rng.randint(100, 1000),
                    "day": day,
                }
                r = rec("POST /advisories", "POST", "/advisories", c.post("/advisories", FEED_TOKEN, ad))
                assert_status(r, 201)
                advs.append(ad)

        # Occasional exploit, yank, freeze
        if day > 5 and advs and rng.random() < 0.25:
            ad = rng.choice(advs)
            aid = ad["advisory_id"]
            if aid not in exploited:
                r = rec("POST /advisories/{id}/exploited", "POST", f"/advisories/{aid}/exploited",
                        c.post(f"/advisories/{aid}/exploited", FEED_TOKEN, {"day": day}))
                assert_status(r, 200)
                exploited[aid] = day
        if day > 20 and day % 6 == 0 and total_yanks < 30:
            eco, pkg = rng.choice(gen_pkgs)
            h = hist[(eco, pkg)]
            if len(h) > 2:
                yk = (eco, pkg, version_key(eco, h[-2]))
                if yk not in yanked:
                    r = rec("POST /yanks", "POST", "/yanks",
                            c.post("/yanks", FEED_TOKEN, {"ecosystem": eco, "package": pkg, "version": h[-2], "day": day}))
                    assert_status(r, 200)
                    yanked.add(yk)
                    total_yanks += 1
        if day % 5 == 0 and total_freezes < 40:
            d = rng.choice(deps)
            did = d["deployment_id"]
            fr_end = min(n_days - 1, day + 2)
            r = rec("POST /freezes", "POST", "/freezes",
                    c.post("/freezes", OPS_TOKEN, {"deployment_id": did, "from": day, "until": fr_end, "day": day}))
            assert_status(r, 201)
            freezes.setdefault(did, []).append((day, fr_end))
            total_freezes += 1

        # Daily plan
        slots = rng.randint(4, 10)
        if day % 20 == 0:
            print(f"  [vol day {day}] rels={total_releases} advs={len(advs)} max_ms={ {k: round(v, 1) for k, v in sorted(per_ep_max.items())} }", flush=True)
        try:
            rp = rec("POST /plans", "POST", "/plans", c.post("/plans", OPS_TOKEN, {"day": day, "slots": slots}))
        except Exception as exc:
            raise AssertionError(f"POST /plans failed on day {day} (slots={slots}, rels={total_releases}, advs={len(advs)}, max_ms={ {k: round(v, 1) for k, v in sorted(per_ep_max.items())} }): {exc}") from exc
        assert_status(rp, 201, f"plan day {day}")
        upgrades = rp.body["plan"]["upgrades"]
        assert slot_cost(upgrades) <= slots, f"day {day}: slot cost {slot_cost(upgrades)} > {slots}"
        seen_dp = set()
        for u in upgrades:
            did, eco, pkg, ver = u["deployment_id"], u["ecosystem"], u["package"], u["version"]
            assert (did, eco, pkg) not in seen_dp, f"duplicate upgrade on day {day}: {u}"
            seen_dp.add((did, eco, pkg))
            assert (day % 7) in dep_by_id[did]["windows"], f"upgrade outside window day {day}: {u}"
            assert not any(a <= day <= b for a, b in freezes.get(did, ())), f"upgrade on frozen dep day {day}: {u}"
            assert (eco, pkg, version_key(eco, ver)) not in yanked, f"upgrade to yanked release day {day}: {u}"
        for did in {u["deployment_id"] for u in upgrades}:
            assert not broken(did, upgrades), f"day {day}: rule 3 broken on {did}"

        # Apply upgrades via scans only for touched deployments
        by_dep: dict[str, list[dict]] = {}
        for u in upgrades:
            by_dep.setdefault(u["deployment_id"], []).append(u)
        for did, us in by_dep.items():
            for u in us:
                running[did][(u["ecosystem"], u["package"])] = u["version"]
            payload = [{"ecosystem": e, "package": p, "version": v} for (e, p), v in sorted(running[did].items())]
            r = rec("POST /deployments/{id}/scans", "POST", f"/deployments/{did}/scans",
                    c.post(f"/deployments/{did}/scans", SCANNER_TOKEN, {"day": day, "packages": payload}))
            assert_status(r, 200)

        # Periodic live + as_of reads
        if day % 10 == 0 or day == n_days - 1:
            rs = rec("GET /summary", "GET", "/summary", c.get("/summary", token=OPS_TOKEN))
            assert_status(rs, 200)
            loss += rs.body["risk"]
            re_ = rec("GET /exposures", "GET", "/exposures", c.get("/exposures", token=OPS_TOKEN, params={"limit": 50}))
            assert_status(re_, 200)
            if day > 0:
                past_d = day // 2
                rec("GET /summary?as_of", "GET", "/summary", c.get("/summary", token=OPS_TOKEN, params={"as_of": past_d}))
                rec("GET /exposures?as_of", "GET", "/exposures", c.get("/exposures", token=OPS_TOKEN, params={"as_of": past_d, "limit": 50}))
                rec("GET /deployments/{id}?as_of", "GET", "/deployments/d000", c.get("/deployments/d000", token=OPS_TOKEN, params={"as_of": past_d}))
        else:
            rs = rec("GET /summary", "GET", "/summary", c.get("/summary", token=OPS_TOKEN))
            assert_status(rs, 200)
            loss += rs.body["risk"]

    slowest = max(timings, key=lambda t: t["ms"])
    over_half = [t for t in timings if t["ms"] > 500.0]
    over_full = [t for t in timings if t["ms"] > 1000.0]
    stats = {
        "seed": seed,
        "teams": n_teams,
        "deployments": n_deps,
        "packages": len(pkg_keys),
        "releases": total_releases,
        "advisories": len(advs),
        "yanks": total_yanks,
        "freezes": total_freezes,
        "days": n_days,
        "loss": loss,
        "requests_timed": len(timings),
        "slowest": slowest,
        "over_0.5s": len(over_half),
        "over_1.0s": len(over_full),
        "per_endpoint_max_ms": {k: round(v, 2) for k, v in sorted(per_ep_max.items())},
    }
    if over_half:
        raise AssertionError(
            f"{len(over_half)} requests exceeded 0.5s half-limit (over_1.0s={len(over_full)}); "
            f"stats={stats} slow_rows={over_half[:20]}"
        )
    return stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--previous-base-url", default=None)
    ap.add_argument("--restart-cmd", default=None)
    ap.add_argument("--mode", default="functional",
                    choices=["functional", "upgrade", "concurrency", "durability", "volume", "all"])
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    c = Client(args.base_url, timeout=10.0)

    suite: list[tuple[str, Callable[[], dict]]] = []
    if args.mode in ("functional", "all"):
        suite.extend([
            ("release_requires_validation_and_records", lambda: check_release_requires_validation_and_records(c)),
            ("top_level_and_via", lambda: check_top_level_and_via(c)),
            ("plan_rule3_compatibility", lambda: check_plan_rule3_compatibility(c)),
            ("plan_rule4_bundle_closure", lambda: check_plan_rule4_bundle_closure(c)),
            ("as_of_history_and_check_order", lambda: check_as_of_history_and_check_order(c)),
            ("export_import_stage3", lambda: check_export_import_stage3(c)),
        ])
    if args.mode in ("upgrade", "all"):
        suite.append(("upgrade_from_stage2_export", lambda: check_upgrade_from_stage2_export(c, args.previous_base_url)))
    if args.mode in ("concurrency", "all"):
        suite.append(("concurrency_50_stage3", lambda: check_concurrency_50_stage3(c)))
    if args.mode in ("durability", "all"):
        suite.append(("durability_sigkill_stage3", lambda: check_durability_sigkill_stage3(c, args.restart_cmd)))
    if args.mode in ("volume", "all"):
        suite.append(("volume_180d_stage3_and_timing", lambda: check_volume_180d_stage3_and_timing(c)))

    results = []
    passed = failed = 0
    for name, fn in suite:
        t0 = time.perf_counter()
        try:
            detail = fn()
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            print(f"[PASS] {name} ({ms} ms)")
            results.append({"name": name, "status": "PASS", "ms": ms, "detail": detail})
            passed += 1
        except Exception as exc:
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            print(f"[FAIL] {name} ({ms} ms): {exc}")
            results.append({"name": name, "status": "FAIL", "ms": ms, "error": str(exc)})
            failed += 1

    out_path = os.path.join(args.out_dir, f"verify-stage3-{args.mode}.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({
            "mode": args.mode,
            "base_url": args.base_url,
            "previous_base_url": args.previous_base_url,
            "passed": passed,
            "failed": failed,
            "results": results,
        }, fh, indent=2)
    print(f"\nSummary: {passed} passed, {failed} failed -> {out_path}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
