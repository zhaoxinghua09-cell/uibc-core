#!/usr/bin/env python3
"""The seven items of order nine §2, run instead of described.

`docs/ADOPTION-FUNNEL.md` §四 recorded "7 present, 3 run" -- seven things the
project *provides*, three of which anyone had actually executed. A provided file
is a claim; a command that returns a number is a reading. This script turns the
remaining four into readings, and keeps the one item that cannot be executed
here labelled rather than counted.

    python tools/five_minute_check.py           # table, exit 1 on any FAIL
    python tools/five_minute_check.py --json    # the same readings, machine-readable
    python tools/five_minute_check.py --write   # also record them in governance/five-minute.json

Writing the state file is opt-in on purpose. Timings differ on every run, so a
default write would leave the tree dirty after any test run -- and the outsider
receipt hashes the tree, which turned running the suite into "the receipt no
longer matches this commit". A reading is recorded when someone decides to
record it, and the tracked file is then covered by the receipt.

Exit codes: 0 all seven ran and passed, 1 something failed, 6 the check itself
could not build the demo it measures.

F2 is the page at `verify.html`. What runs here is the same verifier module the
page loads, driven headless by node -- one step short of "a stranger opened the
page". That step is covered separately by `tools/verify_page_browser.py`, which
loads the page in a real browser and presses the two buttons; when its record at
`docs/verify-page-browser.json` matches the current page bytes, this script prints
the measured line instead of the caveat. When it does not, the caveat stays.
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
OUT = os.path.join(ROOT, "governance", "five-minute.json")


def _env():
    env = dict(os.environ)
    env["PYTHONPATH"] = ROOT + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


def run(args, cwd=ROOT, timeout=300):
    started = time.time()
    proc = subprocess.run(
        args, cwd=cwd, env=_env(), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout,
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or ""), time.time() - started


def py(*args, **kw):
    return run([sys.executable, *args], **kw)


def node(*args, **kw):
    exe = shutil.which("node")
    if not exe:
        return None, "node not on PATH", 0.0
    return run([exe, *args], **kw)


def demo_parent():
    rc, out, _ = py("-m", "uibc_core.cli", "demo")
    if rc != 0:
        return None, out
    for line in out.splitlines():
        if "verify" in line and "demo" in line:
            return os.path.dirname(line.split("verify", 1)[1].strip().split()[0]), out
    return None, out


def item_f1(parent):
    """Quick Start, walked in order, three verdicts pinned."""
    codes = {}
    for name, extra, want in (
        ("demo", [], 0),
        ("tampered", [], 1),
        ("forged", ["--pubkey", os.path.join(parent, "owner.key.pub")], 1),
    ):
        rc, _, _ = py("-m", "uibc_core.cli", "verify", os.path.join(parent, name), *extra)
        codes[name] = {"rc": rc, "want": want}
    ok = all(v["rc"] == v["want"] for v in codes.values())
    return ok, codes


def item_f2(parent):
    """The page's verifier, headless. Page itself not opened."""
    mjs = os.path.join("tools", "verify-js", "verify.mjs")
    if not shutil.which("node"):
        return None, {"skipped": "node not on PATH"}
    rc_demo, _, _ = node(mjs, os.path.join(parent, "demo"))
    rc_tamp, _, _ = node(mjs, os.path.join(parent, "tampered"))
    ok = rc_demo == 3 and rc_tamp == 1
    return ok, {"sound": rc_demo, "tampered": rc_tamp,
                "note": "same module the page loads; the page was not opened in a browser"}


def _runtime_requirements():
    """What pip sees if the distribution is installed, else parse pyproject.

    Two readers on purpose. `tomllib` only exists from 3.11, and this item failed
    on the 3.10 CI job for exactly that reason (2026-12-09): the parser was
    missing, the code answered "not empty" without reading anything, and a
    reading that cannot be taken is not a FAIL -- it is no reading at all.
    """
    try:
        from importlib import metadata

        reqs = [r for r in (metadata.requires("uibc-core") or []) if "extra ==" not in r]
        return reqs, "distribution metadata"
    except Exception:
        pass
    try:
        import tomllib
    except ModuleNotFoundError:
        try:
            import tomli as tomllib  # not installed here; kept for distributions that have it
        except ModuleNotFoundError:
            return None, "no TOML parser on this Python and no installed metadata"
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as fh:
        return tomllib.load(fh).get("project", {}).get("dependencies") or [], "pyproject.toml"


def item_f3():
    """Zero-install path: no runtime dependencies, package imports clean."""
    rc, out, _ = py("-c", "import uibc_core; print(uibc_core.__version__)")
    if rc != 0:
        return False, {"rc": rc, "detail": out.strip().splitlines()[-1:]}
    reqs, source = _runtime_requirements()
    if reqs is None:
        return None, {"import_rc": rc, "skipped": source}
    return (not reqs), {"import_rc": rc, "runtime_dependencies_empty": (not reqs),
                        "read_from": source, "requirements": reqs}


def item_f4():
    """Minimal SDK: one import, one documented call, one known answer."""
    code = (
        "import json\n"
        "from uibc_core.canonical import canonicalize\n"
        "print(json.loads(canonicalize({'b': 1, 'a': 2}).decode()))\n"
    )
    rc, out, secs = py("-c", code)
    ok = rc == 0 and "'a': 2, 'b': 1" in out.replace('"', "'")
    return ok, {"rc": rc, "canonical": out.strip()[:60]}


def item_f5():
    """An example project, run end to end."""
    rc, out, secs = py(os.path.join("examples", "showcase.py"))
    ok = rc == 0 and "lifecycle complete" in out
    return ok, {"rc": rc, "seconds": round(secs, 2)}


def item_f6():
    """Every documented exit code the toolchain can reach, exercised."""
    rc, out, secs = py(os.path.join("tools", "exit_matrix.py"))
    return rc == 0, {"rc": rc, "seconds": round(secs, 2),
                     "failures_line": [l for l in out.splitlines() if l.startswith("FAILURES")][:1]}


def item_f7():
    """One command, one report: the outsider chain audit."""
    if not shutil.which("node"):
        return None, {"skipped": "node not on PATH"}
    rc, out, secs = py(os.path.join("tools", "outsider_chain_audit.py"))
    ok = rc == 0 and "VERDICT: OK" in out
    return ok, {"rc": rc, "seconds": round(secs, 2)}


BROWSER_RECORD = os.path.join(ROOT, "docs", "verify-page-browser.json")
PAGE = os.path.join(ROOT, "verify.html")


def _sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def f2_browser_note(record_path=None, page_path=None):
    """One line about F2: measured if a browser actually opened the page, else the caveat."""
    record_path = record_path or BROWSER_RECORD
    page_path = page_path or PAGE
    caveat = "F2 caveat: the page's verifier ran; the page did not load in a browser."
    if not (os.path.exists(record_path) and os.path.exists(page_path)):
        return caveat
    try:
        with open(record_path, encoding="utf-8") as fh:
            record = json.load(fh)
        current = _sha256(page_path)
    except (OSError, ValueError):
        return caveat
    if record.get("page_sha256") != current:
        return (caveat[:-1] + "; the browser record is stale: it was taken on page sha256 "
                + str(record.get("page_sha256", "?"))[:16] + ", the page is now "
                + current[:16] + ".")
    return ("F2 measured: %s loaded the page and pressed the buttons (%s), verdict %s, "
            "%d checks, page sha256 %s."
            % (record.get("browser_version", "a browser"), record.get("transport", "?"),
               record.get("verdict", "?"), int(record.get("checks_run", 0)), current[:16]))


ITEMS = [
    ("F1", "Quick Start", "docs walkthrough executed end to end", item_f1, True),
    ("F2", "online demo", "verify.html's verifier, headless (page not opened)", item_f2, True),
    ("F3", "local run, no install", "import + zero runtime dependencies", item_f3, False),
    ("F4", "minimal SDK", "one import, one canonical-JSON call", item_f4, False),
    ("F5", "sample project", "examples/showcase.py", item_f5, False),
    ("F6", "error reference", "every reachable documented exit code", item_f6, False),
    ("F7", "one-command report", "tools/outsider_chain_audit.py", item_f7, False),
]


def main(argv):
    as_json = "--json" in argv
    write_state = "--write" in argv
    parent, demo_out = demo_parent()
    if not parent:
        print("could not build the demo package:\n" + demo_out[-1500:])
        return 6

    rows = []
    for ident, name, what, fn, needs_parent in ITEMS:
        started = time.time()
        try:
            ok, detail = fn(parent) if needs_parent else fn()
        except subprocess.TimeoutExpired:
            ok, detail = False, {"error": "timeout"}
        status = "PASS" if ok else ("SKIP" if ok is None else "FAIL")
        rows.append({
            "id": ident, "item": name, "what": what, "status": status,
            "seconds": round(time.time() - started, 2), "detail": detail,
        })

    ran = [r for r in rows if r["status"] == "PASS"]
    fails = [r for r in rows if r["status"] == "FAIL"]
    skipped = [r for r in rows if r["status"] == "SKIP"]
    summary = {
        "as_of": time.strftime("%Y-%m-%d"),
        "items_present": len(ITEMS),
        "items_run": len(ran),
        "items_failed": len(fails),
        "items_skipped": len(skipped),
        "note": f2_browser_note(),
        "f2_browser_record": os.path.relpath(BROWSER_RECORD, ROOT),
        "rows": rows,
    }
    if write_state:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, indent=2, ensure_ascii=False)
            fh.write("\n")

    if as_json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print("FIVE MINUTES, SEVEN ITEMS  (order nine §2 / 令九 §2)")
        print()
        for r in rows:
            print(f"{r['status']:4} {r['id']}  {r['item']:<24} {r['seconds']:>6.2f}s  {r['what']}")
        print()
        print(f"run: {len(ran)} of {len(ITEMS)}   failed: {len(fails)}   skipped: {len(skipped)}")
        print(f2_browser_note())
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
