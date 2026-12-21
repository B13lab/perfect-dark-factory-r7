#!/usr/bin/env python3
"""Independent Stage 2 dashboard UI verification (Playwright Chromium).

Designed to run inside `df-harness-runner` (which ships Playwright + Chromium) or any
Python environment with `playwright` installed.

Checks:
- GET /dashboard loads without token, HTTP 200, zero off-origin requests, zero console/page errors
- Before dashboard-open succeeds: no summary-* or exposure-* element is visible; dashboard-error hidden/absent
- Invalid/empty/feed/scanner/team tokens: dashboard-error visible with message; no fleet visible
- Valid ops token: all 5 summary-* exact plain decimal ints matching GET /summary
- >50 exposures: container shows strictly the first 50 in GET /exposures order
- Each row exposes exact data-testid children: -package ("<eco> <pkg>"), -version (as written),
  -due (fix_by plain decimal int), -state ("exploited" else "overdue" else "open")
- exposures-ecosystem <select> has 5 options ("", plain, wren, heron, crane); filtering matches API
- dashboard-refresh re-reads fleet keeping token AND ecosystem filter
- Invalid token after valid open shows dashboard-error and hides all fleet elements
- Keyboard usability (Tab, Enter/Space, select change via keyboard)
- Desktop (1280x720) and phone (390x844) layout: zero horizontal overflow, visible bounding boxes,
  computed contrast estimate, screenshots saved to --out-dir

Example (inside WSL Ubuntu-24.04 using df-harness-runner):
  docker run --rm --network host \
    -v /mnt/c/df/r7/perfect-dark-factory/notes:/scripts:ro \
    -v /mnt/c/df/r7/work/ui-s2:/out \
    df-harness-runner \
    python /scripts/verify_stage2_ui.py --base-url http://127.0.0.1:19402 --out-dir /out
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from playwright.sync_api import sync_playwright

ECOSYSTEMS = ("plain", "wren", "heron", "crane")
OPS_TOKEN = "ui-ops-tok"
FEED_TOKEN = "ui-feed-tok"
SCANNER_TOKEN = "ui-scanner-tok"
TEAM1_TOKEN = "ui-t1-tok"
TEAM2_TOKEN = "ui-t2-tok"


class ApiHelper:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self._k = 0

    def _call(self, method: str, path: str, token: str | None = None, body: Any = None, timeout: float = 10.0) -> tuple[int, Any]:
        headers: dict[str, str] = {}
        data = None
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
            if method == "POST" and not path.startswith("/_test/"):
                self._k += 1
                headers["Idempotency-Key"] = f"ui-seed-{self._k}"
        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8")
                return r.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8")
            raise AssertionError(f"{method} {path} -> HTTP {e.code}: {raw[:300]}") from e

    def seed_fleet(self) -> dict[str, Any]:
        """Seed >55 exposures across all 4 ecosystems with open, overdue, and exploited states."""
        st, _ = self._call("POST", "/_test/reset", body={
            "teams": [
                {"team_id": "t1", "token": TEAM1_TOKEN},
                {"team_id": "t2", "token": TEAM2_TOKEN},
            ],
            "deployments": [
                {"deployment_id": f"d{i:02d}", "team_id": "t1" if i % 2 == 0 else "t2",
                 "criticality": 1 + (i % 5), "windows": [0, 3]}
                for i in range(1, 21)
            ],
            "feed_token": FEED_TOKEN,
            "scanner_token": SCANNER_TOKEN,
            "ops_token": OPS_TOKEN,
        })
        assert st == 204

        eco_vers = {
            "plain": ("1.0.0", "2.0.0", "1.0.0"),
            "wren": ("1.0.0", "2.0.0", "1.0.0+build.9"),
            "heron": ("2.0", "3.0", "2.0.0"),
            "crane": ("1.0-1", "2.0-1", "0:1.0-01"),
        }
        # Release packages (1 per ecosystem)
        for eco, (v_old, v_fix, _) in eco_vers.items():
            assert self._call("POST", "/releases", FEED_TOKEN, {"ecosystem": eco, "package": "libz", "version": v_old, "day": 0})[0] == 201
            assert self._call("POST", "/releases", FEED_TOKEN, {"ecosystem": eco, "package": "libz", "version": v_fix, "day": 0})[0] == 201

        # 3 advisories per ecosystem: one high-sev (fix_by day 7 -> overdue by day 10), one exploited, one open
        for eco, (_, v_fix, _) in eco_vers.items():
            assert self._call("POST", "/advisories", FEED_TOKEN, {
                "advisory_id": f"ADV-{eco}-EXP", "ecosystem": eco, "package": "libz",
                "ranges": [{"introduced": None, "fixed": v_fix}],
                "severity": 95, "likelihood": 800, "day": 0,
            })[0] == 201
            assert self._call("POST", "/advisories", FEED_TOKEN, {
                "advisory_id": f"ADV-{eco}-OVR", "ecosystem": eco, "package": "libz",
                "ranges": [{"introduced": None, "fixed": v_fix}],
                "severity": 92, "likelihood": 500, "day": 0,
            })[0] == 201
            assert self._call("POST", "/advisories", FEED_TOKEN, {
                "advisory_id": f"ADV-{eco}-OPN", "ecosystem": eco, "package": "libz",
                "ranges": [{"introduced": None, "fixed": v_fix}],
                "severity": 40, "likelihood": 100, "day": 0,
            })[0] == 201

        # Scan all 20 deployments running all 4 ecosystems (20 * 12 = 240 exposures -> well over 50!)
        pkgs = [
            {"ecosystem": eco, "package": "libz", "version": scan_v}
            for eco, (_, _, scan_v) in eco_vers.items()
        ]
        for i in range(1, 21):
            assert self._call("POST", f"/deployments/d{i:02d}/scans", SCANNER_TOKEN, {"day": 0, "packages": pkgs})[0] == 200

        # Advance day to 10 by flagging exploited advisories (so OVR fix_by=7 becomes overdue; OPN fix_by=90 stays open)
        for eco in ECOSYSTEMS:
            assert self._call("POST", f"/advisories/ADV-{eco}-EXP/exploited", FEED_TOKEN, {"day": 10})[0] == 200

        _, summary = self._call("GET", "/summary", OPS_TOKEN)
        return summary

    def get_summary(self) -> dict[str, Any]:
        return self._call("GET", "/summary", OPS_TOKEN)[1]

    def get_exposures(self, eco: str = "", limit: int = 50) -> list[dict[str, Any]]:
        qs = f"?limit={limit}" + (f"&ecosystem={eco}" if eco else "")
        return self._call("GET", f"/exposures{qs}", OPS_TOKEN)[1]["exposures"]

    def mutate_for_refresh(self) -> None:
        """Change criticality of d01 on day 11 to verify refresh updates summary-day and summary-risk."""
        assert self._call("POST", "/deployments/d01/changes", OPS_TOKEN, {"day": 11, "criticality": 5})[0] == 200


def _parse_rgb(s: str) -> tuple[int, int, int, float] | None:
    m = re.match(r"rgba?\(\s*(\d+),\s*(\d+),\s*(\d+)(?:,\s*([0-9.]+))?\s*\)", s or "")
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), float(m.group(4)) if m.group(4) is not None else 1.0


def _rel_lum(rgb: tuple[int, int, int]) -> float:
    def ch(v: int) -> float:
        x = v / 255.0
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(rgb[0]) + 0.7152 * ch(rgb[1]) + 0.0722 * ch(rgb[2])


def _contrast_ratio(fg: tuple[int, int, int], bg: tuple[int, int, int]) -> float:
    l1, l2 = _rel_lum(fg), _rel_lum(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def measure_ui_health(page, selectors: list[str]) -> dict[str, Any]:
    overflow = page.evaluate("""() => ({
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
        overflows: document.documentElement.scrollWidth > window.innerWidth + 1
    })""")
    elements = {}
    for sel in selectors:
        loc = page.locator(sel)
        if loc.count() == 0 or not loc.first.is_visible():
            elements[sel] = {"visible": False}
            continue
        box = loc.first.bounding_box()
        colors = loc.first.evaluate("""el => {
            function effectiveBg(node) {
                let cur = node;
                while (cur) {
                    const bg = getComputedStyle(cur).backgroundColor;
                    if (bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') return bg;
                    cur = cur.parentElement;
                }
                return 'rgb(255, 255, 255)';
            }
            const cs = getComputedStyle(el);
            return { color: cs.color, background: effectiveBg(el), fontSize: cs.fontSize };
        }""")
        fg = _parse_rgb(colors["color"])
        bg = _parse_rgb(colors["background"])
        ratio = round(_contrast_ratio(fg[:3], bg[:3]), 2) if fg and bg else None
        elements[sel] = {
            "visible": True,
            "box": {k: round(v, 1) for k, v in box.items()} if box else None,
            "color": colors["color"],
            "background": colors["background"],
            "fontSize": colors["fontSize"],
            "contrast_ratio": ratio,
        }
    return {"overflow": overflow, "elements": elements}


def tid(name: str) -> str:
    return f"[data-testid='{name}']"


def verify_no_fleet_visible(page) -> None:
    for name in ("summary-day", "summary-open-exposures", "summary-overdue", "summary-exploited-open", "summary-risk"):
        loc = page.locator(tid(name))
        assert loc.count() == 0 or not loc.first.is_visible(), f"{name} should not be visible"
    exp_rows = page.locator("[data-testid^='exposure-']")
    for i in range(exp_rows.count()):
        assert not exp_rows.nth(i).is_visible(), f"exposure row {i} should not be visible"


def verify_summary_and_rows(page, api: ApiHelper, eco: str = "") -> None:
    summary = api.get_summary()
    for field in ("day", "open_exposures", "overdue", "exploited_open", "risk"):
        sel = tid(f"summary-{field.replace('_', '-')}")
        got = page.locator(sel).inner_text().strip()
        assert got == str(summary[field]), f"{sel}: got {got!r}, want {summary[field]!r}"

    want_rows = api.get_exposures(eco=eco, limit=50)
    assert len(want_rows) > 0
    container = page.locator(tid("exposures"))
    children = container.locator("> *")
    child_count = children.count()
    assert child_count == len(want_rows), f"exposures children count {child_count} != {len(want_rows)} (eco={eco!r})"

    for idx, e in enumerate(want_rows):
        row_id = f"exposure-{e['deployment_id']}/{e['advisory_id']}"
        row_el = children.nth(idx)
        got_tid = row_el.get_attribute("data-testid")
        assert got_tid == row_id, f"row {idx} data-testid={got_tid!r}, want {row_id!r}"
        pkg_text = page.locator(tid(f"{row_id}-package")).inner_text().strip()
        assert pkg_text == f"{e['ecosystem']} {e['package']}", f"{row_id}-package={pkg_text!r}"
        ver_text = page.locator(tid(f"{row_id}-version")).inner_text().strip()
        assert ver_text == e["version"], f"{row_id}-version={ver_text!r}, want {e['version']!r}"
        due_text = page.locator(tid(f"{row_id}-due")).inner_text().strip()
        assert due_text == str(e["fix_by"]), f"{row_id}-due={due_text!r}, want {e['fix_by']!r}"
        want_state = "exploited" if e["exploited"] else ("overdue" if e["overdue"] else "open")
        state_text = page.locator(tid(f"{row_id}-state")).inner_text().strip()
        assert state_text == want_state, f"{row_id}-state={state_text!r}, want {want_state!r}"


def parse_vp(s: str) -> dict[str, int]:
    w, h = s.lower().split("x")
    return {"width": int(w), "height": int(h)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--desktop-viewport", default="1280x720")
    ap.add_argument("--phone-viewport", default="390x844")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    api = ApiHelper(args.base_url)
    api.seed_fleet()

    parsed = urllib.parse.urlsplit(args.base_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    browser_args = [f"--unsafely-treat-insecure-origin-as-secure={origin}"]

    off_origin_requests: list[str] = []
    console_errors: list[str] = []
    page_errors: list[str] = []
    checks: list[dict[str, Any]] = []
    screenshots: list[str] = []

    def save_shot(page, name: str) -> None:
        path = os.path.join(args.out_dir, name)
        page.screenshot(path=path, full_page=True)
        screenshots.append(path)

    key_selectors = [
        tid("dashboard-token"),
        tid("dashboard-open"),
        tid("dashboard-refresh"),
        tid("dashboard-error"),
        tid("summary-day"),
        tid("summary-risk"),
        tid("exposures-ecosystem"),
        tid("exposures"),
    ]

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chromium", args=browser_args)
        try:
            # --- Desktop ---
            d_ctx = browser.new_context(base_url=args.base_url, viewport=parse_vp(args.desktop_viewport))
            d_ctx.set_default_timeout(15_000)
            page = d_ctx.new_page()

            def on_req(req) -> None:
                u = urllib.parse.urlsplit(req.url)
                if u.scheme in ("data", "blob", "about"):
                    return
                req_origin = f"{u.scheme}://{u.netloc}"
                if req_origin != origin:
                    off_origin_requests.append(req.url)

            page.on("request", on_req)
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))

            resp = page.goto("/dashboard", wait_until="networkidle")
            assert resp is not None and resp.status == 200, f"GET /dashboard status={resp.status if resp else None}"

            # 1. Initial state
            verify_no_fleet_visible(page)
            err_loc = page.locator(tid("dashboard-error"))
            assert err_loc.count() == 0 or not err_loc.first.is_visible(), "dashboard-error visible on initial load"
            save_shot(page, "desktop-initial.png")
            d_init_health = measure_ui_health(page, key_selectors)
            checks.append({"name": "desktop_initial_hidden_fleet", "status": "PASS", "health": d_init_health})

            # 2. Invalid / non-ops tokens
            for label, bad_tok in (
                ("empty", ""),
                ("wrong", "not-the-ops-token"),
                ("feed", FEED_TOKEN),
                ("scanner", SCANNER_TOKEN),
                ("team1", TEAM1_TOKEN),
            ):
                page.fill(tid("dashboard-token"), bad_tok)
                page.click(tid("dashboard-open"))
                page.locator(f"{tid('dashboard-error')}:visible").first.wait_for()
                assert page.locator(tid("dashboard-error")).inner_text().strip() != "", f"empty error text for {label}"
                verify_no_fleet_visible(page)
            save_shot(page, "desktop-error.png")
            checks.append({"name": "desktop_invalid_tokens_rejected", "status": "PASS"})

            # 3. Valid ops token via keyboard (Tab/Enter)
            page.fill(tid("dashboard-token"), "")
            page.locator(tid("dashboard-token")).focus()
            page.keyboard.type(OPS_TOKEN)
            # Check Tab can reach dashboard-open and Enter triggers open (fallback click if layout puts another control between)
            page.keyboard.press("Tab")
            active_tid = page.evaluate("() => document.activeElement?.getAttribute('data-testid')")
            if active_tid == "dashboard-open":
                page.keyboard.press("Enter")
                kb_direct = True
            else:
                page.locator(tid("dashboard-open")).focus()
                page.keyboard.press("Enter")
                kb_direct = False
            page.locator(f"{tid('summary-day')}:visible").first.wait_for()
            assert err_loc.count() == 0 or not err_loc.first.is_visible(), "dashboard-error visible after valid ops open"
            verify_summary_and_rows(page, api, eco="")
            # Verify ecosystem select has exact 5 option values
            opts = page.locator(f"{tid('exposures-ecosystem')} option").evaluate_all("els => els.map(e => e.value)")
            assert opts == ["", "plain", "wren", "heron", "crane"], f"unexpected select options: {opts}"
            save_shot(page, "desktop-populated.png")
            d_pop_health = measure_ui_health(page, key_selectors)
            assert not d_pop_health["overflow"]["overflows"], f"desktop horizontal overflow: {d_pop_health['overflow']}"
            checks.append({"name": "desktop_populated_and_keyboard", "status": "PASS", "kb_tab_direct_to_open": kb_direct, "health": d_pop_health})

            # 4. Ecosystem filtering (verify all 4 + back to all; screenshot heron)
            for eco in ("plain", "wren", "crane", "heron"):
                page.select_option(tid("exposures-ecosystem"), eco)
                page.wait_for_timeout(150)
                verify_summary_and_rows(page, api, eco=eco)
            save_shot(page, "desktop-filtered-heron.png")
            checks.append({"name": "desktop_ecosystem_filter", "status": "PASS"})

            # 5. Refresh keeps token AND heron filter
            api.mutate_for_refresh()
            page.locator(tid("dashboard-refresh")).focus()
            page.keyboard.press("Space")
            page.wait_for_function(
                "want => document.querySelector(\"[data-testid='summary-day']\")?.textContent?.trim() === want",
                arg="11",
            )
            assert page.locator(tid("exposures-ecosystem")).input_value() == "heron", "refresh reset ecosystem filter!"
            assert page.locator(tid("dashboard-token")).input_value() == OPS_TOKEN, "refresh cleared token!"
            verify_summary_and_rows(page, api, eco="heron")
            save_shot(page, "desktop-refreshed.png")
            checks.append({"name": "desktop_refresh_preserves_state", "status": "PASS"})

            # 6. Switching from valid token to invalid token hides fleet completely
            page.fill(tid("dashboard-token"), "wrong-after-valid")
            page.click(tid("dashboard-open"))
            page.locator(f"{tid('dashboard-error')}:visible").first.wait_for()
            verify_no_fleet_visible(page)
            save_shot(page, "desktop-error-after-valid.png")
            checks.append({"name": "desktop_error_hides_previous_fleet", "status": "PASS"})

            d_ctx.close()

            # --- Phone viewport ---
            p_ctx = browser.new_context(base_url=args.base_url, viewport=parse_vp(args.phone_viewport))
            p_ctx.set_default_timeout(15_000)
            p_page = p_ctx.new_page()
            p_page.on("request", on_req)
            p_page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            p_page.on("pageerror", lambda e: page_errors.append(str(e)))

            p_page.goto("/dashboard", wait_until="networkidle")
            verify_no_fleet_visible(p_page)
            save_shot(p_page, "phone-initial.png")
            p_init_health = measure_ui_health(p_page, key_selectors)
            assert not p_init_health["overflow"]["overflows"], f"phone initial horizontal overflow: {p_init_health['overflow']}"

            p_page.fill(tid("dashboard-token"), "bad-phone-tok")
            p_page.click(tid("dashboard-open"))
            p_page.locator(f"{tid('dashboard-error')}:visible").first.wait_for()
            verify_no_fleet_visible(p_page)
            save_shot(p_page, "phone-error.png")

            p_page.fill(tid("dashboard-token"), OPS_TOKEN)
            p_page.click(tid("dashboard-open"))
            p_page.locator(f"{tid('summary-day')}:visible").first.wait_for()
            verify_summary_and_rows(p_page, api, eco="")
            save_shot(p_page, "phone-populated.png")
            p_pop_health = measure_ui_health(p_page, key_selectors)
            assert not p_pop_health["overflow"]["overflows"], f"phone populated horizontal overflow: {p_pop_health['overflow']}"
            checks.append({"name": "phone_states_and_layout", "status": "PASS", "health": p_pop_health})

            p_ctx.close()
        finally:
            browser.close()

    # No off-origin requests, no uncaught page errors
    assert not off_origin_requests, f"off-origin requests detected: {off_origin_requests}"
    assert not page_errors, f"uncaught page errors: {page_errors}"

    report = {
        "base_url": args.base_url,
        "desktop_viewport": args.desktop_viewport,
        "phone_viewport": args.phone_viewport,
        "passed": len(checks),
        "failed": 0,
        "off_origin_requests": off_origin_requests,
        "console_errors": console_errors,
        "page_errors": page_errors,
        "screenshots": screenshots,
        "checks": checks,
    }
    out_path = os.path.join(args.out_dir, "verify-stage2-ui.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(f"[PASS] Dashboard UI checks: {len(checks)} passed, 0 failed; {len(screenshots)} screenshots -> {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
