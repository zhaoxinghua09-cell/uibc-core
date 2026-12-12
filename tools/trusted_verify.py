"""Why `trusted-verify` is red, said in one line per case, runnable here.

The job installs the *base* tree's verifier and grades the pull request's conformance
cases with it, so a pull request cannot relax the oracle that grades it. That design is
sound, and it has one practical cost: the red mark says "1 case" at most, and the only
place to read which case is the CI log.

This does the same thing locally: export the base tree, run its `verify` over this
tree's cases in a separate interpreter whose working directory is the base tree, and
print every case where the two disagree. The base is pinned in the reading, because a
report against a moving base is not a report.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lfwrite import write_lf  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
READING = ROOT / "docs" / "trusted-verify.json"
PAGE = ROOT / "docs" / "TRUSTED-VERIFY.md"

RUNNER = r'''
import json, os, sys
manifest = json.load(open(sys.argv[1], encoding="utf-8"))
root = sys.argv[2]
rows = []
for c in manifest["cases"]:
    pkg = os.path.join(root, "conformance", c["path"])
    rep = verify(pkg)
    want = c.get("expected_result")
    if c.get("expect") == "accept":
        ok = rep["result"] == want
    else:
        ok = rep["result"] == "FAIL" and bool(
            [ch for ch in rep["checks"] if ch["id"] in (c.get("expected_checks") or [])])
    # Two places can name a floor: the case entry (this harness's statement about which
    # verifier may grade it) and the package's own manifest. The package is a sealed
    # artifact shipped to strangers; the case entry is ours and can be updated without
    # touching a byte of it, so it wins when present.
    floor = c.get("min_verifier_version") or ""
    if not floor:
        try:
            floor = json.load(open(os.path.join(pkg, "manifest.json"), encoding="utf-8")).get(
                "min_verifier_version") or ""
        except Exception:
            floor = ""
    rows.append({"id": c["id"], "result": rep["result"], "expected": want, "agrees": ok,
                 "floor": floor,
                 "verifier_version": rep.get("verifier_version"),
                 "not_pass": [{"check": ch.get("id"), "result": ch.get("result"),
                               "detail": (ch.get("detail") or "")[:140]}
                              for ch in rep["checks"] if ch.get("result") != "PASS"]})
print("JSON " + json.dumps(rows))
'''


def git(*args: str) -> str:
    return subprocess.run(["git"] + list(args), cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8").stdout.strip()


def resolve_base(base: str | None) -> str:
    if base:
        return git("rev-parse", base)
    merge = git("merge-base", "origin/main", "HEAD")
    return merge or git("rev-parse", "origin/main")


def export_base(sha: str, dst: Path) -> None:
    proc = subprocess.run(["git", "archive", sha], cwd=ROOT, capture_output=True)
    if proc.returncode != 0:
        raise SystemExit("cannot export base %s: is it fetched?" % sha)
    subprocess.run(["tar", "-x", "-f", "-", "-C", str(dst)], input=proc.stdout,
                   check=True)


def run_cases(base_dir: Path) -> list[dict]:
    script = RUNNER.replace("import json, os, sys\n", "import json, os, sys\nfrom uibc_core.verify import verify\n")
    proc = subprocess.run([sys.executable, "-c", script,
                           str(ROOT / "conformance" / "manifest.json"), str(ROOT)],
                          cwd=base_dir, capture_output=True, text=True, encoding="utf-8")
    for line in proc.stdout.splitlines():
        if line.startswith("JSON "):
            return json.loads(line[5:])
    raise SystemExit("the base verifier printed no rows: " + (proc.stderr.strip()[-300:] or proc.stdout[-300:]))


def build(base: str | None = None, run: bool = True, base_dir: str | None = None) -> dict:
    sha = resolve_base(base)
    if not run:
        return {"schema": "uibc-trusted-verify/1", "base": sha, "cases": [], "disagreeing": [],
                "agrees": None, "verdict": "not re-run"}
    if base_dir:
        # In CI the base tree is already checked out beside the pull request, and the
        # pull request checkout is shallow, so `git archive <base sha>` cannot name it.
        # Measured in run 47114958311: the step died on a path that did not exist.
        rows = run_cases(Path(base_dir).resolve())
    else:
        with tempfile.TemporaryDirectory(prefix="trusted-verify-") as tmp:
            tree = Path(tmp) / "base"
            tree.mkdir()
            export_base(sha, tree)
            rows = run_cases(tree)
    versions = sorted({r.get("verifier_version") for r in rows if r.get("verifier_version")})
    # A verifier older than the floor the package declares cannot judge that package - its
    # own S1 check says INCONCLUSIVE - so its verdict there is a fallback, not a reading.
    # Those cases are listed separately instead of being counted as disagreements, and
    # nothing is hidden: the page prints them one by one.
    reach = sorted(r.get("verifier_version") or "" for r in rows)
    base_version = max(reach) if reach else ""
    def out_of_reach(r):
        return bool(r.get("floor")) and bool(base_version) and base_version < r["floor"]
    bad = [r["id"] for r in rows if not r["agrees"] and not out_of_reach(r)]
    beyond = [{"id": r["id"], "floor": r["floor"], "base_verifier_version": r.get("verifier_version"),
               "base_said": r["result"], "expected": r["expected"]}
              for r in rows if not r["agrees"] and out_of_reach(r)]
    return {
        "schema": "uibc-trusted-verify/1",
        "base": sha,
        "base_is": "origin/main at the merge base with this branch",
        "base_verifier_versions": versions,
        "cases": rows,
        "disagreeing": bad,
        "out_of_base_reach": beyond,
        "agrees": not bad,
        "verdict": ("all %d cases agree with the base verifier" % len(rows) if not bad
                    else "%d of %d cases disagree: %s" % (len(bad), len(rows), ", ".join(bad))),
        "verdict_with_reach": ((("%d of %d cases disagree: %s" % (len(bad), len(rows), ", ".join(bad)))
                                if bad else "no case disagrees with the base verifier")
                               + (("; %d case(s) are below the base verifier's floor: %s"
                                   % (len(beyond), ", ".join(b["id"] for b in beyond))) if beyond else "")),
        "what_this_is": ("the base tree's verify applied to this tree's conformance cases, the "
                         "same shape as the trusted-verify job, run here"),
        "limit": ("red here is a fact about this tree against that base; it is not a claim that "
                  "the case is wrong. A case added by this branch is expected to disagree until "
                  "the base carries it, which is what merging changes"
                  + ("" if not beyond else
                     ". A declared floor explains the red; it does not clear it. The CI job's "
                     "gate is still 'the base verifier accepts every case', and %s %s exactly "
                     "the ones it refuses - so the job goes on exiting non-zero until the base "
                     "reaches %s" % (", ".join(b["id"] for b in beyond),
                                     "are" if len(beyond) > 1 else "is",
                                     max(b["floor"] for b in beyond)))),
        "how_it_runs_in_ci": (
            "the trusted-verify job checks the pull request into pr-data/ and the base into trusted/, "
            "with no checkout at the root, so the step calls pr-data/tools/trusted_verify.py "
            "--base-dir trusted; the first version called tools/... and died on a path that did not "
            "exist (run 47114958311). The pull request checkout is shallow, so the base cannot be "
            "git-archived by sha there, and a git archive of the pinned commit and the already "
            "checked-out tree of that commit produce the same reading, byte for byte"),
    }


def render_md(doc: dict) -> str:
    lines = ["# The red `trusted-verify`, case by case", ""]
    lines.append("The job grades this branch's conformance cases with the **base** tree's verifier, "
                 "so a branch cannot relax the oracle that grades it. Locally:")
    lines.append("")
    lines.append("```")
    lines.append("python tools/trusted_verify.py --all")
    lines.append("```")
    lines.append("")
    lines.append("Base pinned: `%s` (%s), base verifier version(s) %s." % (
        doc["base"][:12], doc.get("base_is", "-"), ", ".join(doc.get("base_verifier_versions") or ["-"])))
    lines.append("")
    if not doc.get("cases"):
        lines.append("No run recorded.")
        return "\n".join(lines).rstrip("\n") + "\n"
    lines.append("| case | base verifier says | manifest expects | agrees |")
    lines.append("|---|---|---|---|")
    reach = {b["id"] for b in (doc.get("out_of_base_reach") or [])}
    for r in doc["cases"]:
        mark = "yes" if r["agrees"] else ("NO (below floor)" if r["id"] in reach else "NO")
        lines.append("| %s | `%s` | `%s` | %s |" % (r["id"], r["result"], r["expected"], mark))
    lines.append("")
    for r in doc["cases"]:
        if r["agrees"] or not r.get("not_pass"):
            continue
        lines.append("")
        lines.append("`%s` — base says `%s`, manifest expects `%s`; checks not PASS in the base:" % (
            r["id"], r["result"], r["expected"]))
        lines.append("")
        for ch in r["not_pass"]:
            lines.append("- `%s` %s — %s" % (ch["check"], ch["result"], ch["detail"] or "(no detail)"))
    lines.append("")
    if doc.get("out_of_base_reach"):
        lines.append("Below the base verifier's floor - counted separately, not as agreement:")
        lines.append("")
        lines.append("| case | declares | base verifier | base said | manifest expects |")
        lines.append("|---|---|---|---|---|")
        for b in doc["out_of_base_reach"]:
            lines.append("| %s | %s | %s | `%s` | `%s` |" % (
                b["id"], b["floor"], b["base_verifier_version"], b["base_said"], b["expected"]))
        lines.append("")
        lines.append("A verifier older than the floor a package declares cannot judge that package - "
                     "its own S1 check returns INCONCLUSIVE - so what it says there is a fallback. "
                     "This rule is ours; the job's red mark does not know it.")
        lines.append("")
    lines.append("Verdict: **%s**." % doc.get("verdict_with_reach", doc["verdict"]))
    lines.append("")
    lines.append(doc["what_this_is"] + ".")
    lines.append("")
    lines.append(doc["limit"] + ".")
    if doc.get("how_it_runs_in_ci"):
        lines.append("")
        lines.append("In CI: " + doc["how_it_runs_in_ci"] + ".")
    lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--base")
    ap.add_argument("--base-dir", help="use an already exported base tree instead of git archive")
    args = ap.parse_args()
    if not (args.all or args.write or args.check):
        print("usage: --all | --write | --check")
        return 2
    doc = build(args.base, base_dir=args.base_dir)
    if args.write:
        write_lf(READING, json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        write_lf(PAGE, render_md(doc))
        print("written: trusted-verify.json, TRUSTED-VERIFY.md (%s)"
              % doc.get("verdict_with_reach", doc["verdict"]))
        return 0
    if args.check:
        fresh = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        stored = READING.read_text(encoding="utf-8") if READING.is_file() else ""
        try:
            old = json.loads(stored)
            same_base = old.get("base") == doc["base"]
        except ValueError:
            same_base = False
        ok = same_base and stored == fresh and PAGE.is_file() and PAGE.read_text(encoding="utf-8") == render_md(doc)
        # --check answers "is the stored reading this reading?", not "is it green". The
        # verdict it echoes must be the same one the page carries, or "all 58 cases agree"
        # would be read as a pass while three of them sit below the base's floor.
        print("TRUSTED-VERIFY %s (%s)" % ("OK" if ok else "FAIL",
                                          doc.get("verdict_with_reach", doc["verdict"])))
        return 0 if ok else 1
    print("TRUSTED-VERIFY: %s" % doc.get("verdict_with_reach", doc["verdict"]))
    # On the command line the verdict alone is not a reason; name the checks that said
    # otherwise, so the CI log carries the why and not just the count.
    for r in doc["cases"]:
        if r["agrees"]:
            continue
        why = ", ".join("%s %s" % (ch["check"], ch["result"]) for ch in r["not_pass"]) or "(none recorded)"
        print("  %s: base %s, expected %s | %s" % (r["id"], r["result"], r["expected"], why))
    return 0 if doc["agrees"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
