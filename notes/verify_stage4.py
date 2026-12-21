#!/usr/bin/env python3
"""Independent Stage 4 verification suite for Exposure (authoritative spec: stage-4.md).

Covers all six Stage 4 parts plus Stage 3 export upgrade, 50-concurrency, SIGKILL durability,
and cold 180-day full-volume latency checks (<= 0.5 s half-limit / <= 1.0 s hard limit).

Usage:
  python notes/verify_stage4.py --base-url http://127.0.0.1:8080 --mode functional --out-dir C:\\df\\r7\\work\\verify-s4
  python notes/verify_stage4.py --base-url http://127.0.0.1:8080 --previous-base-url http://127.0.0.1:8081 \\
      --restart-cmd "docker restart --signal KILL <name>" --mode all --out-dir C:\\df\\r7\\work\\verify-s4
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import random
import re
import shlex
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from typing import Any

ECOSYSTEMS = ("plain", "wren", "heron", "crane")
_N = r"(?:0|[1-9][0-9]{0,8})"
_PLAIN_RE = re.compile(rf"({_N})\.({_N})\.({_N})")
_WREN_RE = re.compile(
    rf"({_N})\.({_N})\.({_N})(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
_HERON_RE = re.compile(rf"(?:({_N})!)?({_N}(?:\.{_N}){{0,4}})(?:(a|b|rc)({_N})|\.(post|dev)({_N}))?")
_CRANE_RE = re.compile(rf"(?:({_N}):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?")
_HERON_RANK = {"dev": 0, "a": 1, "b": 2, "rc": 3, None: 4, "post": 5}
_CRANE_END = ((0,), 0)

FEED_TOKEN = "s4-feed-tok"
SCANNER_TOKEN = "s4-scan-tok"
OPS_TOKEN = "s4-ops-tok"


def _cw(ch: str) -> int:
    return -1 if ch == "~" else 300 if ch == "." else 301 if ch == "+" else ord(ch)


def _cpart(text: str) -> tuple:
    runs = []
    for l, d in re.findall(r"([^0-9]*)([0-9]*)", text):
        if l or d:
            runs.append((tuple(_cw(c) for c in l) + (0,), int(d or "0")))
    runs.append(_CRANE_END)
    return tuple(runs)


def version_key(eco: str, text: str) -> tuple:
    if eco == "plain":
        return tuple(int(g) for g in _PLAIN_RE.fullmatch(text).groups())
    if eco == "wren":
        m = _WREN_RE.fullmatch(text)
        core = tuple(int(g) for g in m.groups()[:3])
        pre = m.group(4)
        if pre is None:
            return (core, 1, ())
        parts = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split("."))
        return (core, 0, parts)
    if eco == "heron":
        m = _HERON_RE.fullmatch(text)
        epoch = int(m.group(1) or "0")
        nums = [int(x) for x in m.group(2).split(".")]
        while len(nums) > 1 and nums[-1] == 0:
            nums.pop()
        tag = m.group(3) or m.group(5)
        tnum = int(m.group(4) or m.group(6) or "0")
        return (epoch, tuple(nums), _HERON_RANK[tag], tnum)
    if eco == "crane":
        m = _CRANE_RE.fullmatch(text)
        epoch = int(m.group(1) or "0")
        up = _cpart(m.group(2))
        rev = _cpart(m.group(3)) if m.group(3) else _cpart("0")
        return (epoch, up, rev)
    raise ValueError(f"unknown ecosystem: {eco}")


def older_version(eco: str, a: str, b: str) -> bool:
    return version_key(eco, a) < version_key(eco, b)


def in_range(eco: str, v: str, rng: dict) -> bool:
    vk = version_key(eco, v)
    intro = rng.get("introduced")
    fixed = rng.get("fixed")
    if intro is not None and vk < version_key(eco, intro):
        return False
    if fixed is not None and vk >= version_key(eco, fixed):
        return False
    return True


def inside_ranges(eco: str, v: str, ranges: list[dict]) -> bool:
    return any(in_range(eco, v, r) for r in ranges)


def fix_by_for(opened_day: int, severity: int) -> int:
    if severity >= 90:
        return opened_day + 7
    if severity >= 70:
        return opened_day + 30
    if severity >= 40:
        return opened_day + 90
    return opened_day + 180


def exposure_weight(criticality: int, severity: int, exploited_day: int | None, day: int, fix_by: int) -> int:
    mult_exp = 10 if (exploited_day is not None and exploited_day <= day) else 1
    mult_due = 5 if day > fix_by else 1
    return criticality * severity * mult_exp * mult_due


def _version_for(eco: str, major: int, minor: int) -> str:
    if eco == "plain":
        return f"{major}.{minor}.0"
    if eco == "wren":
        return f"{major}.{minor}.0"
    if eco == "heron":
        return f"{major}.{minor}"
    return f"{major}.{minor}-1"


@dataclass
class Resp:
    status: int
    body: bytes
    ms: float

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8")) if self.body else None


class Client:
    def __init__(self, base_url: str, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def req(
        self,
        method: str,
        path: str,
        token: str | None = None,
        body: Any = None,
        headers: dict[str, str] | None = None,
        auto_idem: bool = False,
        params: dict[str, Any] | None = None,
    ) -> Resp:
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        hdrs = dict(headers or {})
        if token is not None:
            hdrs["Authorization"] = f"Bearer {token}"
        if auto_idem and "Idempotency-Key" not in hdrs:
            hdrs["Idempotency-Key"] = f"k-{uuid.uuid4().hex}"
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
                return Resp(resp.status, raw, (time.perf_counter() - t0) * 1000.0)
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            return Resp(exc.code, raw, (time.perf_counter() - t0) * 1000.0)

    def get(self, path: str, token: str | None = None, **kw) -> Resp:
        return self.req("GET", path, token=token, **kw)

    def post(self, path: str, token: str | None = None, body: Any = None, **kw) -> Resp:
        return self.req("POST", path, token=token, body=body, **kw)


def assert_status(r: Resp, code: int, msg: str = "") -> Resp:
    if r.status != code:
        raise AssertionError(f"Expected HTTP {code}, got {r.status} ({msg}): {r.body[:300]!r}")
    return r


def assert_error(r: Resp, code: int, err: str, msg: str = "") -> Resp:
    assert_status(r, code, msg)
    payload = r.json()
    got = payload.get("error", {}).get("code") if isinstance(payload, dict) and isinstance(payload.get("error"), dict) else None
    if got != err:
        raise AssertionError(f"Expected error={err!r}, got {got!r} ({msg}): {payload!r}")
    return r


def small_fleet() -> dict:
    return {
        "teams": [
            {"team_id": "t1", "token": "s4-t1-tok"},
            {"team_id": "t2", "token": "s4-t2-tok"},
        ],
        "deployments": [
            {"deployment_id": "d1", "team_id": "t1", "criticality": 2, "windows": [0, 1, 2, 3, 4, 5, 6]},
            {"deployment_id": "d2", "team_id": "t1", "criticality": 3, "windows": [0, 1, 2, 3, 4, 5, 6]},
            {"deployment_id": "d3", "team_id": "t2", "criticality": 1, "windows": [0, 1, 2, 3, 4, 5, 6]},
        ],
        "feed_token": FEED_TOKEN,
        "scanner_token": SCANNER_TOKEN,
        "ops_token": OPS_TOKEN,
    }


def reset(c: Client, fleet: dict | None = None) -> None:
    assert_status(c.post("/_test/reset", body=fleet or small_fleet()), 204, "reset")


def wait_healthy(base_url: str, timeout: float = 60.0) -> None:
    c = Client(base_url, timeout=5.0)
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = c.get("/health")
            if r.status == 200:
                return
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Service at {base_url} did not become healthy within {timeout}s")


def _seed_libz(c: Client) -> None:
    for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
        assert_status(c.post("/releases", FEED_TOKEN, {"package": "libz", "version": v, "day": 0}, auto_idem=True), 201)
    assert_status(
        c.post(
            "/advisories",
            FEED_TOKEN,
            {"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": None, "fixed": "1.1.0"}], "severity": 50, "likelihood": 10, "day": 0},
            auto_idem=True,
        ),
        201,
    )
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 0, "packages": [{"package": "libz", "version": "1.0.0"}]}, auto_idem=True), 200)
    assert_status(c.post("/deployments/d2/scans", SCANNER_TOKEN, {"day": 0, "packages": [{"package": "libz", "version": "1.1.0"}]}, auto_idem=True), 200)


# --- Functional checks ------------------------------------------------------------------

def check_amendments_and_withdrawals(c: Client) -> dict:
    reset(c)
    _seed_libz(c)

    # Validation checks
    assert_error(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 2}, auto_idem=True), 422, "validation_failed", "empty amendment")
    assert_error(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 2, "severity": 101}, auto_idem=True), 422, "validation_failed", "bad severity")
    assert_error(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 2, "severity": 80}), 422, "validation_failed", "missing idem key")
    assert_error(c.post("/advisories/A1/withdrawal", FEED_TOKEN, {"day": 2, "severity": 80}, auto_idem=True), 422, "validation_failed", "extra field withdrawal")
    assert_error(c.post("/advisories/NOPE/amendments", FEED_TOKEN, {"day": 2, "severity": 80}, auto_idem=True), 404, "not_found", "unknown amend")
    assert_error(c.post("/advisories/NOPE/withdrawal", FEED_TOKEN, {"day": 2}, auto_idem=True), 404, "not_found", "unknown withdraw")
    assert_error(c.post("/advisories/A1/amendments", OPS_TOKEN, {"day": 2, "severity": 80}, auto_idem=True), 403, "forbidden", "ops cannot amend")

    # Initial fields
    r_adv = assert_status(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 3, "ranges": [{"introduced": None, "fixed": "1.2.0"}], "severity": 85}, headers={"Idempotency-Key": "am-1"}), 200).json()["advisory"]
    assert r_adv["amended_day"] == 3 and r_adv["withdrawn_day"] is None and r_adv["severity"] == 85
    # Idempotency replay
    r_rep = assert_status(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 3, "ranges": [{"introduced": None, "fixed": "1.2.0"}], "severity": 85}, headers={"Idempotency-Key": "am-1"}), 200).json()["advisory"]
    assert r_rep == r_adv
    assert_error(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 3, "severity": 40}, headers={"Idempotency-Key": "am-1"}), 409, "idempotency_key_reuse", "amend reuse")

    exps = assert_status(c.get("/exposures", OPS_TOKEN), 200).json()["exposures"]
    by_dep = {e["deployment_id"]: e for e in exps}
    assert set(by_dep) == {"d1", "d2"}
    assert by_dep["d1"]["opened_day"] == 0 and by_dep["d1"]["fix_by"] == 30  # severity 85 on day read
    assert by_dep["d2"]["opened_day"] == 3 and by_dep["d2"]["fix_by"] == 33
    # Historical as_of=2 still sees old severity 50 -> fix_by 90, only d1
    exps_2 = assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 2}), 200).json()["exposures"]
    assert len(exps_2) == 1 and exps_2[0]["deployment_id"] == "d1" and exps_2[0]["fix_by"] == 90

    # Withdraw
    rw = assert_status(c.post("/advisories/A1/withdrawal", FEED_TOKEN, {"day": 5}, auto_idem=True), 200).json()["advisory"]
    assert rw["withdrawn_day"] == 5 and rw["amended_day"] == 3
    assert assert_status(c.get("/exposures", OPS_TOKEN), 200).json()["exposures"] == []
    assert len(assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 4}), 200).json()["exposures"]) == 2
    assert_error(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 5, "severity": 10}, auto_idem=True), 409, "withdrawn", "amend withdrawn")
    assert_error(c.post("/advisories/A1/withdrawal", FEED_TOKEN, {"day": 5}, auto_idem=True), 409, "withdrawn", "double withdraw")
    assert_error(c.post("/advisories/A1/exploited", FEED_TOKEN, {"day": 5}, auto_idem=True), 409, "withdrawn", "flag withdrawn")
    return {"checked": True}


def check_late_exploited_since(c: Client) -> dict:
    reset(c)
    for v in ("1.0.0", "1.1.0"):
        assert_status(c.post("/releases", FEED_TOKEN, {"package": "libz", "version": v, "day": 0}, auto_idem=True), 201)
    assert_status(c.post("/advisories", FEED_TOKEN, {"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": None, "fixed": "1.1.0"}], "severity": 50, "likelihood": 10, "day": 5}, auto_idem=True), 201)
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 5, "packages": [{"package": "libz", "version": "1.0.0"}]}, auto_idem=True), 200)

    assert_error(c.post("/advisories/A1/exploited", FEED_TOKEN, {"day": 10, "since": 11}, auto_idem=True), 422, "validation_failed", "since > day")
    assert_error(c.post("/advisories/A1/exploited", FEED_TOKEN, {"day": 10, "since": -1}, auto_idem=True), 422, "validation_failed", "since < 0")
    assert_error(c.post("/advisories/A1/exploited", FEED_TOKEN, {"day": 10, "since": "6"}, auto_idem=True), 422, "validation_failed", "since str")
    assert_error(c.post("/advisories/A1/exploited", FEED_TOKEN, {"day": 10, "since": True}, auto_idem=True), 422, "validation_failed", "since bool")
    assert_error(c.post("/advisories/A1/exploited", FEED_TOKEN, {"day": 10, "since": 4}, auto_idem=True), 409, "before_publication", "since < pub")

    got = assert_status(c.post("/advisories/A1/exploited", FEED_TOKEN, {"day": 10, "since": 7}, auto_idem=True), 200).json()["advisory"]
    assert got["exploited_day"] == 7
    assert assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 6}), 200).json()["exposures"][0]["exploited"] is False
    assert assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 7}), 200).json()["exposures"][0]["exploited"] is True
    assert assert_status(c.get("/summary", OPS_TOKEN, params={"as_of": 6}), 200).json()["risk"] == 2 * 50
    assert assert_status(c.get("/summary", OPS_TOKEN, params={"as_of": 7}), 200).json()["risk"] == 2 * 50 * 10
    return {"checked": True}


def check_exposures_over_time_and_fix_by(c: Client) -> dict:
    reset(c)
    _seed_libz(c)
    # Day 1: amend severity down to 20 -> fix_by 180; Day 2: amend up to 95 -> fix_by 7
    assert_status(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 1, "severity": 20}, auto_idem=True), 200)
    assert_status(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 2, "severity": 95}, auto_idem=True), 200)
    assert assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 0}), 200).json()["exposures"][0]["fix_by"] == 90
    assert assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 1}), 200).json()["exposures"][0]["fix_by"] == 180
    assert assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 2}), 200).json()["exposures"][0]["fix_by"] == 7

    # Same-day close & reopen by moment ordering
    assert_status(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 4, "ranges": [{"introduced": None, "fixed": "1.0.0"}]}, auto_idem=True), 200)
    assert_status(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 4, "ranges": [{"introduced": None, "fixed": "1.1.0"}]}, auto_idem=True), 200)
    e = assert_status(c.get("/exposures", OPS_TOKEN), 200).json()["exposures"][0]
    assert e["opened_day"] == 4 and e["fix_by"] == 11
    return {"checked": True}


def check_late_scans_and_last_scan_day(c: Client) -> dict:
    reset(c)
    _seed_libz(c)
    # Advance highest accepted day to 20
    assert_status(c.post("/releases", FEED_TOKEN, {"package": "other", "version": "1.0.0", "day": 20}, auto_idem=True), 201)
    # Non-scan stale_time remains strict
    assert_error(c.post("/releases", FEED_TOKEN, {"package": "other", "version": "1.1.0", "day": 19}, auto_idem=True), 409, "stale_time", "non-scan stale")
    assert_error(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 19, "severity": 40}, auto_idem=True), 409, "stale_time", "amend stale")
    # Scan 15 days late rejected; 14 days late accepted
    assert_error(c.post("/deployments/d3/scans", SCANNER_TOKEN, {"day": 5, "packages": [{"package": "libz", "version": "1.0.0"}]}, auto_idem=True), 409, "stale_time", "scan 15d late")
    assert_status(c.post("/deployments/d3/scans", SCANNER_TOKEN, {"day": 6, "packages": [{"package": "libz", "version": "1.0.0"}]}, auto_idem=True), 200)
    assert_status(c.post("/deployments/d3/scans", SCANNER_TOKEN, {"day": 12, "packages": [{"package": "libz", "version": "1.1.0"}]}, auto_idem=True), 200)
    # Late scan dated 8 (between 6 and 12) must only cover 8..11, not override day 12, and last_scan_day remains 12
    assert_status(c.post("/deployments/d3/scans", SCANNER_TOKEN, {"day": 8, "packages": [{"package": "libz", "version": "1.2.0"}]}, auto_idem=True), 200)
    d3 = assert_status(c.get("/deployments/d3", OPS_TOKEN), 200).json()["deployment"]
    assert d3["last_scan_day"] == 12 and d3["packages"][0]["version"] == "1.1.0"
    assert [e["deployment_id"] for e in assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 7}), 200).json()["exposures"]] == ["d1", "d3"]
    assert [e["deployment_id"] for e in assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 8}), 200).json()["exposures"]] == ["d1"]
    return {"checked": True}


def check_known_and_as_of_history(c: Client) -> dict:
    reset(c)
    _seed_libz(c)
    assert_status(c.post("/releases", FEED_TOKEN, {"package": "other", "version": "1.0.0", "day": 20}, auto_idem=True), 201)
    # Check order & validation
    assert_error(c.get("/exposures", OPS_TOKEN, params={"known": 5}), 422, "validation_failed", "known without as_of")
    assert_error(c.get("/summary", OPS_TOKEN, params={"known": 5}), 422, "validation_failed", "summary known without as_of")
    assert_error(c.get("/exposures", OPS_TOKEN, params={"as_of": 10, "known": 9}), 422, "validation_failed", "known < as_of")
    assert_error(c.get("/exposures", OPS_TOKEN, params={"as_of": 10, "known": 21}), 422, "validation_failed", "known > highest")
    assert_error(c.get("/exposures", OPS_TOKEN, params={"as_of": 10, "known": "abc"}), 422, "validation_failed", "known non-int")
    assert_error(c.get("/exposures", OPS_TOKEN, params={"as_of": 99, "known": 1}), 422, "validation_failed", "as_of before known")

    # Late scan dated day 10 arrives on day 20 (after highest accepted day jumped past 15)
    assert_status(c.post("/deployments/d3/scans", SCANNER_TOKEN, {"day": 10, "packages": [{"package": "libz", "version": "1.0.0"}]}, auto_idem=True), 200)
    # Present view knows d3 was exposed at day 10
    now_10 = assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 10}), 200).json()["exposures"]
    assert [e["deployment_id"] for e in now_10] == ["d1", "d3"]
    # Known at day 15 (before day 20 request arrived) does NOT know about d3's late scan
    knew_15 = assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 10, "known": 15}), 200).json()["exposures"]
    assert [e["deployment_id"] for e in knew_15] == ["d1"]
    s_now = assert_status(c.get("/summary", OPS_TOKEN, params={"as_of": 10}), 200).json()
    s_knew = assert_status(c.get("/summary", OPS_TOKEN, params={"as_of": 10, "known": 15}), 200).json()
    assert s_now["open_exposures"] == 2 and s_knew["open_exposures"] == 1
    assert s_now["risk"] == 3 * 50 and s_knew["risk"] == 2 * 50
    return {"checked": True}


def check_acceptances_and_rule4(c: Client) -> dict:
    reset(c)
    _seed_libz(c)
    assert_error(c.post("/acceptances", "s4-t1-tok", {"deployment_id": "d1", "advisory_id": "A1", "until": 4, "day": 5}, auto_idem=True), 422, "validation_failed", "until < day")
    assert_error(c.post("/acceptances", "s4-t2-tok", {"deployment_id": "d1", "advisory_id": "A1", "until": 20, "day": 5}, auto_idem=True), 404, "not_found", "other team")
    assert_error(c.post("/acceptances", OPS_TOKEN, {"deployment_id": "nope", "advisory_id": "A1", "until": 20, "day": 5}, auto_idem=True), 404, "not_found", "unknown dep")
    assert_error(c.post("/acceptances", OPS_TOKEN, {"deployment_id": "d2", "advisory_id": "A1", "until": 20, "day": 5}, auto_idem=True), 409, "not_exposed", "not exposed")
    assert_error(c.post("/acceptances", OPS_TOKEN, {"deployment_id": "d1", "advisory_id": "NOPE", "until": 20, "day": 5}, auto_idem=True), 409, "not_exposed", "unknown adv")
    assert_error(c.post("/acceptances", FEED_TOKEN, {"deployment_id": "d1", "advisory_id": "A1", "until": 20, "day": 5}, auto_idem=True), 403, "forbidden", "feed forbidden")

    # Overlapping acceptances -> highest until
    a1 = assert_status(c.post("/acceptances", "s4-t1-tok", {"deployment_id": "d1", "advisory_id": "A1", "until": 10, "day": 5}, headers={"Idempotency-Key": "acc-1"}), 201).json()["acceptance"]
    assert a1 == {"deployment_id": "d1", "advisory_id": "A1", "from": 5, "until": 10}
    a1_rep = assert_status(c.post("/acceptances", "s4-t1-tok", {"deployment_id": "d1", "advisory_id": "A1", "until": 10, "day": 5}, headers={"Idempotency-Key": "acc-1"}), 201).json()["acceptance"]
    assert a1_rep == a1
    assert_status(c.post("/acceptances", OPS_TOKEN, {"deployment_id": "d1", "advisory_id": "A1", "until": 20, "day": 6}, auto_idem=True), 201)
    assert assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 4}), 200).json()["exposures"][0]["accepted_until"] is None
    assert assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 5}), 200).json()["exposures"][0]["accepted_until"] == 10
    assert assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 6}), 200).json()["exposures"][0]["accepted_until"] == 20
    assert assert_status(c.get("/summary", OPS_TOKEN), 200).json()["risk"] == 0

    # Plan on accepted day does not need to upgrade accepted exposure (Rule 4 excludes accepted)
    plan = assert_status(c.post("/plans", OPS_TOKEN, {"day": 7, "slots": 1}, auto_idem=True), 201).json()["plan"]
    assert plan["upgrades"] == []
    # Advance past until=20 -> unaccepted again, accepted_until null
    assert_status(c.post("/releases", FEED_TOKEN, {"package": "other", "version": "1.0.0", "day": 21}, auto_idem=True), 201)
    assert assert_status(c.get("/exposures", OPS_TOKEN), 200).json()["exposures"][0]["accepted_until"] is None
    assert assert_status(c.get("/summary", OPS_TOKEN), 200).json()["risk"] == 2 * 50
    return {"checked": True}


def check_export_import_stage4(c: Client) -> dict:
    reset(c)
    _seed_libz(c)
    assert_status(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 2, "severity": 80}, headers={"Idempotency-Key": "exp-am"}), 200)
    assert_status(c.post("/acceptances", "s4-t1-tok", {"deployment_id": "d1", "advisory_id": "A1", "until": 15, "day": 3}, headers={"Idempotency-Key": "exp-acc"}), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"package": "other", "version": "1.0.0", "day": 10}, auto_idem=True), 201)
    assert_status(c.post("/deployments/d3/scans", SCANNER_TOKEN, {"day": 5, "packages": [{"package": "libz", "version": "1.0.0"}]}, auto_idem=True), 200)
    snap = assert_status(c.get("/_test/export"), 200).json()
    expected_now = assert_status(c.get("/exposures", OPS_TOKEN), 200).json()
    expected_knew = assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 5, "known": 8}), 200).json()

    assert_error(c.post("/_test/import", body={"bogus": True}), 422, "validation_failed", "bad import")
    assert_status(c.get("/exposures", OPS_TOKEN), 200)
    reset(c)
    assert_status(c.post("/_test/import", body=snap), 204, "import")
    assert assert_status(c.get("/exposures", OPS_TOKEN), 200).json() == expected_now
    assert assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 5, "known": 8}), 200).json() == expected_knew
    rep = assert_status(c.post("/acceptances", "s4-t1-tok", {"deployment_id": "d1", "advisory_id": "A1", "until": 15, "day": 3}, headers={"Idempotency-Key": "exp-acc"}), 201).json()["acceptance"]
    assert rep == {"deployment_id": "d1", "advisory_id": "A1", "from": 3, "until": 15}
    return {"checked": True}


def check_upgrade_from_stage3_export(c: Client, prev_url: str | None) -> dict:
    if not prev_url:
        return {"skipped": "no --previous-base-url"}
    prev = Client(prev_url)
    reset(prev)
    for v in ("1.0.0", "1.1.0"):
        assert_status(prev.post("/releases", FEED_TOKEN, {"package": "libz", "version": v, "day": 0}, auto_idem=True), 201)
    assert_status(prev.post("/advisories", FEED_TOKEN, {"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": None, "fixed": "1.1.0"}], "severity": 50, "likelihood": 10, "day": 0}, auto_idem=True), 201)
    assert_status(prev.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 0, "packages": [{"package": "libz", "version": "1.0.0"}]}, headers={"Idempotency-Key": "s3-sc"}), 200)
    assert_status(prev.post("/releases", FEED_TOKEN, {"package": "other", "version": "1.0.0", "day": 20}, auto_idem=True), 201)
    s3_doc = assert_status(prev.get("/_test/export"), 200).json()

    reset(c)
    assert_status(c.post("/_test/import", body=s3_doc), 204, "import s3")
    e = assert_status(c.get("/exposures", OPS_TOKEN), 200).json()["exposures"][0]
    assert e["accepted_until"] is None
    # Replay pre-export idempotency key
    assert_status(c.post("/deployments/d1/scans", SCANNER_TOKEN, {"day": 0, "packages": [{"package": "libz", "version": "1.0.0"}]}, headers={"Idempotency-Key": "s3-sc"}), 200)
    # Post-import constraints from stage-4.md
    assert_error(c.post("/deployments/d3/scans", SCANNER_TOKEN, {"day": 19, "packages": []}, auto_idem=True), 409, "stale_time", "scan < imported highest day")
    assert_error(c.get("/exposures", OPS_TOKEN, params={"as_of": 10, "known": 19}), 422, "validation_failed", "known < imported highest day")
    # Continue quarter with Stage 4 amendment + acceptance
    am = assert_status(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 21, "severity": 80}, auto_idem=True), 200).json()["advisory"]
    assert am["amended_day"] == 21 and am["withdrawn_day"] is None
    assert_status(c.post("/acceptances", "s4-t1-tok", {"deployment_id": "d1", "advisory_id": "A1", "until": 30, "day": 21}, auto_idem=True), 201)
    return {"checked": True}


def check_concurrency_50_stage4(c: Client) -> dict:
    reset(c)
    _seed_libz(c)
    assert_status(c.post("/releases", FEED_TOKEN, {"package": "other", "version": "1.0.0", "day": 10}, auto_idem=True), 201)

    errors: list[str] = []
    lock = threading.Lock()

    def worker(i: int) -> None:
        try:
            if i % 5 == 0:
                r = c.get("/exposures", OPS_TOKEN, params={"as_of": 5, "known": 8})
                assert_status(r, 200)
            elif i % 5 == 1:
                r = c.get("/summary", OPS_TOKEN, params={"as_of": 5, "known": 8})
                assert_status(r, 200)
            elif i % 5 == 2:
                r = c.post("/acceptances", "s4-t1-tok", {"deployment_id": "d1", "advisory_id": "A1", "until": 20, "day": 10}, headers={"Idempotency-Key": "conc-acc"})
                assert_status(r, 201)
            elif i % 5 == 3:
                r = c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 10, "severity": 60}, headers={"Idempotency-Key": "conc-am"})
                assert_status(r, 200)
            else:
                r = c.post("/plans", OPS_TOKEN, {"day": 10, "slots": 1}, headers={"Idempotency-Key": f"conc-plan-{i}"})
                if r.status not in (201, 409):
                    raise AssertionError(f"unexpected plan status {r.status}")
        except Exception as exc:
            with lock:
                errors.append(f"w{i}: {exc}")

    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as ex:
        list(ex.map(worker, range(50)))
    if errors:
        raise AssertionError("; ".join(errors[:5]))
    return {"threads": 50, "errors": 0}


def check_durability_sigkill_stage4(c: Client, restart_cmd: str | None) -> dict:
    if not restart_cmd:
        return {"skipped": "no --restart-cmd"}
    reset(c)
    _seed_libz(c)
    assert_status(c.post("/advisories/A1/amendments", FEED_TOKEN, {"day": 2, "severity": 75}, headers={"Idempotency-Key": "dur-am"}), 200)
    assert_status(c.post("/acceptances", "s4-t1-tok", {"deployment_id": "d1", "advisory_id": "A1", "until": 20, "day": 3}, headers={"Idempotency-Key": "dur-acc"}), 201)
    assert_status(c.post("/releases", FEED_TOKEN, {"package": "other", "version": "1.0.0", "day": 10}, auto_idem=True), 201)
    assert_status(c.post("/deployments/d3/scans", SCANNER_TOKEN, {"day": 5, "packages": [{"package": "libz", "version": "1.0.0"}]}, auto_idem=True), 200)
    before_now = assert_status(c.get("/exposures", OPS_TOKEN), 200).json()
    before_knew = assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 5, "known": 8}), 200).json()

    subprocess.check_call(shlex.split(restart_cmd), stdout=subprocess.DEVNULL)
    wait_healthy(c.base_url)

    assert assert_status(c.get("/exposures", OPS_TOKEN), 200).json() == before_now
    assert assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": 5, "known": 8}), 200).json() == before_knew
    rep = assert_status(c.post("/acceptances", "s4-t1-tok", {"deployment_id": "d1", "advisory_id": "A1", "until": 20, "day": 3}, headers={"Idempotency-Key": "dur-acc"}), 201).json()["acceptance"]
    assert rep == {"deployment_id": "d1", "advisory_id": "A1", "from": 3, "until": 20}
    return {"checked": True}


def check_volume_180d_stage4_and_timing(c: Client) -> dict:
    rng = random.Random(20261244)
    teams = [{"team_id": f"t{i:02d}", "token": f"s4-vol-t{i:02d}"} for i in range(20)]
    deployments = [
        {"deployment_id": f"d{i:03d}", "team_id": f"t{i % 20:02d}", "criticality": 1 + (i % 5), "windows": sorted(rng.sample(range(7), rng.randint(2, 5)))}
        for i in range(300)
    ]
    reset(c, {"teams": teams, "deployments": deployments, "feed_token": FEED_TOKEN, "scanner_token": SCANNER_TOKEN, "ops_token": OPS_TOKEN})

    pkgs = [(ECOSYSTEMS[i % 4], f"pkg{i:03d}") for i in range(100)]
    rel_versions: dict[tuple[str, str], list[str]] = {p: [] for p in pkgs}
    dep_running: dict[str, dict[tuple[str, str], str]] = {}
    advs: dict[str, dict] = {}
    withdrawn: set[str] = set()
    pending_late: dict[str, tuple[int, dict[tuple[str, str], str], int]] = {}
    timings: list[dict] = []
    per_ep: dict[str, float] = {}
    rels_count = 0

    def record(label: str, method: str, path: str, r: Resp, day: int) -> None:
        timings.append({"day": day, "label": label, "method": method, "path": path, "status": r.status, "ms": round(r.ms, 3)})
        if r.ms > per_ep.get(label, 0.0):
            per_ep[label] = round(r.ms, 2)

    # Seed initial releases (with simple acyclic deps) & deployments
    for idx, (eco, name) in enumerate(pkgs):
        v = _version_for(eco, 1, 0)
        reqs = []
        if idx >= 10 and idx % 3 == 0:
            base_eco, base_name = pkgs[idx - 10]
            if base_eco == eco:
                reqs = [{"package": base_name, "range": {"introduced": _version_for(eco, 1, 0), "fixed": None}}]
        r = assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": eco, "package": name, "version": v, "day": 0, "requires": reqs}, auto_idem=True), 201)
        record("POST /releases", "POST", "/releases", r, 0)
        rel_versions[(eco, name)].append(v)
        rels_count += 1

    for d in deployments:
        chosen = rng.sample(pkgs, 12)
        run = {p: rel_versions[p][0] for p in chosen}
        dep_running[d["deployment_id"]] = run
        body = {"day": 0, "packages": [{"ecosystem": p[0], "package": p[1], "version": v} for p, v in sorted(run.items())]}
        r = assert_status(c.post(f"/deployments/{d['deployment_id']}/scans", SCANNER_TOKEN, body, auto_idem=True), 200)
        record("POST /deployments/{id}/scans", "POST", f"/deployments/{d['deployment_id']}/scans", r, 0)

    for day in range(180):
        # Releases (~10/day)
        if rels_count < 2900:
            for _ in range(10):
                eco, name = rng.choice(pkgs)
                minor = len(rel_versions[(eco, name)])
                v = _version_for(eco, 1, minor)
                r = assert_status(c.post("/releases", FEED_TOKEN, {"ecosystem": eco, "package": name, "version": v, "day": day}, auto_idem=True), 201)
                record("POST /releases", "POST", "/releases", r, day)
                rel_versions[(eco, name)].append(v)
                rels_count += 1
        # Advisories (~3/day)
        if len(advs) < 590:
            for _ in range(3):
                eco, name = rng.choice(pkgs)
                aid = f"A{len(advs):04d}"
                vs = rel_versions[(eco, name)]
                fixed = vs[-1] if len(vs) > 1 else None
                sev = rng.choice([25, 35, 55, 78, 94])
                body = {"advisory_id": aid, "ecosystem": eco, "package": name, "ranges": [{"introduced": None, "fixed": fixed}], "severity": sev, "likelihood": 10, "day": day}
                r = assert_status(c.post("/advisories", FEED_TOKEN, body, auto_idem=True), 201)
                record("POST /advisories", "POST", "/advisories", r, day)
                advs[aid] = {"eco": eco, "pkg": name, "pub": day, "sev": sev, "fixed": fixed}
        # Occasional amendment, withdrawal, late exploited flag
        if advs and day > 2 and day % 3 == 0:
            aid = rng.choice(list(advs))
            if aid not in withdrawn:
                r = assert_status(c.post(f"/advisories/{aid}/amendments", FEED_TOKEN, {"day": day, "severity": rng.choice([30, 60, 88, 95])}, auto_idem=True), 200)
                record("POST /advisories/{id}/amendments", "POST", f"/advisories/{aid}/amendments", r, day)
        if advs and day > 10 and day % 11 == 0:
            aid = rng.choice(list(advs))
            if aid not in withdrawn:
                r = assert_status(c.post(f"/advisories/{aid}/withdrawal", FEED_TOKEN, {"day": day}, auto_idem=True), 200)
                record("POST /advisories/{id}/withdrawal", "POST", f"/advisories/{aid}/withdrawal", r, day)
                withdrawn.add(aid)
        if advs and day > 5 and day % 4 == 0:
            aid = rng.choice(list(advs))
            if aid not in withdrawn:
                since = max(advs[aid]["pub"], day - rng.randint(0, 5))
                r = c.post(f"/advisories/{aid}/exploited", FEED_TOKEN, {"day": day, "since": since}, auto_idem=True)
                if r.status == 200:
                    record("POST /advisories/{id}/exploited", "POST", f"/advisories/{aid}/exploited", r, day)
        # Deliver due late scans
        for did in list(pending_late):
            sday, snap, deliver = pending_late[did]
            if day >= deliver or day == 179:
                del pending_late[did]
                body = {"day": sday, "packages": [{"ecosystem": p[0], "package": p[1], "version": v} for p, v in sorted(snap.items())]}
                r = assert_status(c.post(f"/deployments/{did}/scans", SCANNER_TOKEN, body, auto_idem=True), 200)
                record("POST /deployments/{id}/scans (late)", "POST", f"/deployments/{did}/scans", r, day)
        # Daily plan + apply upgrades (with 10% simulated failure and 8% late scans)
        if day > 0:
            r = assert_status(c.post("/plans", OPS_TOKEN, {"day": day, "slots": 15}, auto_idem=True), 201)
            record("POST /plans", "POST", "/plans", r, day)
            touched: set[str] = set()
            for u in r.json()["plan"]["upgrades"]:
                if rng.random() < 0.10:
                    continue
                dep_running[u["deployment_id"]][(u["ecosystem"], u["package"])] = u["version"]
                touched.add(u["deployment_id"])
            for did in touched:
                if did in pending_late:
                    continue
                if rng.random() < 0.08:
                    pending_late[did] = (day, dict(dep_running[did]), day + rng.randint(1, 14))
                else:
                    body = {"day": day, "packages": [{"ecosystem": p[0], "package": p[1], "version": v} for p, v in sorted(dep_running[did].items())]}
                    sr = assert_status(c.post(f"/deployments/{did}/scans", SCANNER_TOKEN, body, auto_idem=True), 200)
                    record("POST /deployments/{id}/scans", "POST", f"/deployments/{did}/scans", sr, day)
        # Occasional acceptance on an open exposure (timed at scale)
        if day >= 7 and day % 7 == 0:
            er = assert_status(c.get("/exposures", OPS_TOKEN, params={"limit": 10}), 200)
            record("GET /exposures (vol)", "GET", "/exposures", er, day)
            rows = er.json().get("exposures", [])
            if rows:
                pick = rows[0]
                ar = c.post("/acceptances", OPS_TOKEN, {"deployment_id": pick["deployment_id"], "advisory_id": pick["advisory_id"], "until": min(179, day + 30), "day": day}, auto_idem=True)
                if ar.status == 201:
                    record("POST /acceptances", "POST", "/acceptances", ar, day)
        # Periodic as_of & known+as_of reads
        if day >= 10 and day % 10 == 0:
            as_of = max(0, day - 6)
            known = max(as_of, day - 2)
            r1 = assert_status(c.get("/exposures", OPS_TOKEN, params={"as_of": as_of, "known": known}), 200)
            record("GET /exposures?as_of&known", "GET", "/exposures", r1, day)
            r2 = assert_status(c.get("/summary", OPS_TOKEN, params={"as_of": as_of, "known": known}), 200)
            record("GET /summary?as_of&known", "GET", "/summary", r2, day)
            r3 = assert_status(c.get("/summary", OPS_TOKEN, params={"as_of": as_of}), 200)
            record("GET /summary?as_of", "GET", "/summary", r3, day)
        if day % 30 == 0:
            print(f"  [vol s4 day {day}] rels={rels_count} advs={len(advs)} max_ms={dict(sorted(per_ep.items()))}", flush=True)

    slowest = max(timings, key=lambda t: t["ms"])
    over_05 = sum(1 for t in timings if t["ms"] > 500.0)
    over_10 = sum(1 for t in timings if t["ms"] > 1000.0)
    detail = {
        "days": 180,
        "releases": rels_count,
        "advisories": len(advs),
        "requests_timed": len(timings),
        "slowest": slowest,
        "over_0.5s": over_05,
        "over_1.0s": over_10,
        "per_endpoint_max_ms": dict(sorted(per_ep.items())),
    }
    if over_05 > 0 or over_10 > 0:
        raise AssertionError(f"Timing breach: over_0.5s={over_05}, over_1.0s={over_10}, slowest={slowest}")
    return detail


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--previous-base-url", default=None)
    ap.add_argument("--restart-cmd", default=None)
    ap.add_argument("--mode", choices=("functional", "upgrade", "concurrency", "durability", "volume", "all"), default="functional")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    c = Client(args.base_url)
    suite = []
    if args.mode in ("functional", "all"):
        suite.extend([
            ("amendments_and_withdrawals", lambda: check_amendments_and_withdrawals(c)),
            ("late_exploited_since", lambda: check_late_exploited_since(c)),
            ("exposures_over_time_and_fix_by", lambda: check_exposures_over_time_and_fix_by(c)),
            ("late_scans_and_last_scan_day", lambda: check_late_scans_and_last_scan_day(c)),
            ("known_and_as_of_history", lambda: check_known_and_as_of_history(c)),
            ("acceptances_and_rule4", lambda: check_acceptances_and_rule4(c)),
            ("export_import_stage4", lambda: check_export_import_stage4(c)),
        ])
    if args.mode in ("upgrade", "all"):
        suite.append(("upgrade_from_stage3_export", lambda: check_upgrade_from_stage3_export(c, args.previous_base_url)))
    if args.mode in ("concurrency", "all"):
        suite.append(("concurrency_50_stage4", lambda: check_concurrency_50_stage4(c)))
    if args.mode in ("durability", "all"):
        suite.append(("durability_sigkill_stage4", lambda: check_durability_sigkill_stage4(c, args.restart_cmd)))
    if args.mode in ("volume", "all"):
        suite.append(("volume_180d_stage4_and_timing", lambda: check_volume_180d_stage4_and_timing(c)))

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

    out_path = os.path.join(args.out_dir, f"verify-stage4-{args.mode}.json")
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
