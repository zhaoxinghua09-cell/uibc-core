#!/usr/bin/env python3
"""Open verify.html in a real browser, drive it, and record what it said.

`five_minute_check.py` F2 runs the same verifier module the page loads, driven
headless by node, and prints a caveat saying the page itself was never opened.
That caveat has been true every round, and a caveat repeated is not a check.

This tool closes the gap the honest way: it loads the page over file://, clicks
"Load the sample package", clicks "Verify", and reads the verdict out of the
page's own #out element. It records the page's sha256, the browser it used, the
verdict and the per-check rows. If no browser or driver is available it writes
nothing and says so -- an unmeasured page stays unmeasured rather than claiming
a pass.

    python tools/verify_page_browser.py --write
    python tools/verify_page_browser.py --check    # exit 1 if the record is stale

Exit codes: 0 recorded and consistent, 1 record stale or run failed, 7 no browser
or driver on this machine (nothing written).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "verify.html")
OUT = os.path.join(ROOT, "docs", "verify-page-browser.json")

BROWSERS = ["chromium", "chromium-browser", "google-chrome", "google-chrome-stable"]


def page_sha256():
    with open(PAGE, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def browser():
    for name in BROWSERS:
        path = shutil.which(name)
        if path:
            try:
                version = subprocess.run([path, "--version"], capture_output=True,
                                         text=True, encoding="utf-8", errors="replace", timeout=20).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                version = "version unknown"
            return path, version
    return None, None


def drive(path):
    """Load the page, press the two buttons, return the verdict block and rows."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser_obj = pw.chromium.launch(executable_path=path, headless=True,
                                         args=["--no-sandbox"])
        page = browser_obj.new_page()
        page.goto("file://" + PAGE)
        page.wait_for_timeout(800)
        page.click("#btnSample")
        page.wait_for_timeout(300)
        page.click("#btnRun")
        page.wait_for_timeout(4000)
        text = page.inner_text("#out")
        rows = page.eval_on_selector_all("table tr", "els => els.map(e => e.innerText)")
        browser_obj.close()
    return text, rows


def verdict_of(text):
    first = text.strip().splitlines()[0].strip() if text.strip() else ""
    for candidate in ("PASS", "FAIL", "INCONCLUSIVE", "ERROR"):
        if first == candidate:
            return candidate
    return "UNKNOWN"


def build(path, version, text, rows):
    checks = [r.split("\t")[0] for r in rows if r.strip() and r.split("\t")[0].startswith("S")]
    return {
        "page": "verify.html",
        "page_sha256": page_sha256(),
        "browser_path": path,
        "browser_version": version,
        "transport": "file:// in a headless browser, two button clicks (#btnSample, #btnRun)",
        "verdict": verdict_of(text),
        "checks_run": len(checks),
        "checks": checks,
        "output_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "observed": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def main(argv):
    if "--check" in argv:
        if not os.path.exists(OUT):
            print("NO RECORD: %s does not exist; F2 has never been measured in a browser"
                  % os.path.relpath(OUT, ROOT))
            return 1
        with open(OUT, encoding="utf-8") as fh:
            record = json.load(fh)
        if record.get("page_sha256") != page_sha256():
            print("STALE: the record was taken on a page whose sha256 is %s, current is %s"
                  % (record.get("page_sha256", "?")[:16], page_sha256()[:16]))
            return 1
        print("BROWSER RECORD OK: %s %s, verdict %s, %d checks, page sha256 %s"
              % (record["browser_version"], record["transport"], record["verdict"],
                 record["checks_run"], record["page_sha256"][:16]))
        return 0

    path, version = browser()
    if not path:
        print("NO BROWSER: none of %s on PATH; nothing written, F2 stays unmeasured"
              % ", ".join(BROWSERS))
        return 7
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("NO DRIVER: playwright is not importable; nothing written, F2 stays unmeasured")
        return 7

    text, rows = drive(path)
    record = build(path, version, text, rows)
    if "--write" in argv:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        print("wrote", os.path.relpath(OUT, ROOT))
    print("BROWSER %s: %s, verdict %s, %d checks, page sha256 %s"
          % (version, record["transport"], record["verdict"], record["checks_run"],
             record["page_sha256"][:16]))
    return 0 if record["verdict"] in ("PASS", "FAIL", "INCONCLUSIVE") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
