#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Grade the published conformance corpus with the independent implementation, alone.

Round 73 found a peer (`vaaraio/vaara`) whose checkers import no issuer code and whose
runner can grade someone else's vectors. This repository *has* a second implementation
(`independent_verifier/iverify.py`) and an independent vector check
(`tools/conformance_check.py`), and both say in prose that they never import `uibc_core`.
Prose is not a gate.

This tool makes it one, in three steps:

  1. **static** - parse the imports of both files; anything that resolves to this
     repository (or a module not on the stdlib / `cryptography` allowlist) fails;
  2. **dynamic** - run `iverify` in an isolated process (`python -I`, cwd outside the
     repository) with an import blocker that raises for `uibc_core` and friends, and grade
     all published cases there;
  3. **grading** - apply the corpus's own rules from `conformance/manifest.json` against
     the published expectations, and map independent checks to reference checks through
     `independent_verifier/CHECK-MAP.md` (read from the document, not copied into code).

What this does NOT claim: that the independent implementation is complete. The check map
says which reference checks it covers; a case whose expectation rests on an unmapped check
cannot be satisfied and is reported as `unnamed`, never counted as a pass.

CLI:
  python tools/independent_grading.py --write       # produce docs/independent-grade.json + md
  python tools/independent_grading.py --gate        # fail if the recorded pass count drops
"""

import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IVERIFY = os.path.join(ROOT, "independent_verifier", "iverify.py")
VCHECK = os.path.join(ROOT, "tools", "conformance_check.py")
CHECK_MAP = os.path.join(ROOT, "independent_verifier", "CHECK-MAP.md")
MANIFEST = os.path.join(ROOT, "conformance", "manifest.json")
VECTORS = os.path.join(ROOT, "docs", "conformance", "vectors.json")
OUT_JSON = os.path.join(ROOT, "docs", "independent-grade.json")
OUT_MD = os.path.join(ROOT, "docs", "INDEPENDENT-GRADE.md")

#: Third-party modules the independent side is allowed to use. The criterion is "not this
#: repository's code", not "no dependencies": `conformance_check.py` verifies Ed25519 with
#: `cryptography` and reads RFC 3161 tokens with `asn1crypto` on purpose, rather than with
#: our in-repo primitives. Every addition here needs a reason in this list.
ALLOWED_THIRD_PARTY = {"cryptography", "asn1crypto"}

#: Top-level names that must not be importable inside the proof process.
FORBIDDEN = ("uibc_core", "lgd_core", "verify_node", "adapters", "uibc_bench", "iverify_reference")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def project_tops(root=ROOT):
    """Top-level module names this repository itself provides."""
    tops = set()
    for name in os.listdir(root):
        path = os.path.join(root, name)
        if os.path.isdir(path) and (os.path.exists(os.path.join(path, "__init__.py"))
                                    or any(f.endswith(".py") for f in os.listdir(path)
                                           if os.path.isfile(os.path.join(path, f)))):
            tops.add(name)
        elif name.endswith(".py") and name != "setup.py":
            tops.add(name[:-3])
    return tops


def imports_of(path):
    """Top-level module names imported by `path` (relative imports reported as '.')."""
    tree = ast.parse(open(path, "rb").read().decode("utf-8"))
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                names.append("." * node.level + (node.module or ""))
            elif node.module:
                names.append(node.module.split(".")[0])
    return sorted(set(names))


def audit_file(path, root=ROOT):
    """Return a per-file audit: clean iff every import is stdlib or an allowed third party."""
    stdlib = set(getattr(sys, "stdlib_module_names", ()))
    tops = project_tops(root)
    mods = imports_of(path)
    rows = []
    for m in mods:
        if m.startswith("."):
            kind = "relative"
        elif m in tops and m not in stdlib:
            kind = "project"
        elif m in ALLOWED_THIRD_PARTY:
            kind = "third_party"
        elif m in stdlib:
            kind = "stdlib"
        else:
            kind = "unknown"
        rows.append({"module": m, "kind": kind})
    clean = not [r for r in rows if r["kind"] in ("project", "relative", "unknown")]
    try:
        label = os.path.relpath(path, root).replace("\\", "/")
    except ValueError:            # a copy outside the repository (tests, audits)
        label = os.path.abspath(path).replace("\\", "/")
    return {"path": label,
            "sha256": sha256_file(path), "imports": rows, "clean": clean}


def parse_check_map(path=CHECK_MAP):
    """S-id -> [V-ids] from the mapping table in the document that auditors read.

    Rows look like `| S4 | evidence integrity ... | V4 | partial | ... |`. Missing
    coverage writes an em dash, and a split coverage writes `V1, V7`.
    """
    text = open(path, "r", encoding="utf-8").read()
    mapping = {}
    for line in text.splitlines():
        if not line.startswith("| S"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 4:
            continue
        sid = cells[0]
        if not re.fullmatch(r"S\d+", sid):
            continue
        vs = re.findall(r"V\d+", cells[2])
        mapping[sid] = vs
    return mapping


def blocked_probe_source():
    """A standalone script: forbid the repository, then grade every published case."""
    body = '''
import json, os, runpy, sys

FORBIDDEN = __FORBIDDEN__

class _Block:
    """Refuse every attempt to import this repository's own code."""
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in FORBIDDEN:
            raise ImportError("independent proof: " + name + " is not importable here")
        return None

sys.meta_path.insert(0, _Block())
for name in FORBIDDEN:
    sys.modules[name] = None

def main():
    iverify_path, manifest_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    mod = runpy.run_path(iverify_path)
    fn = mod["independent_verify"]
    manifest = json.load(open(manifest_path, encoding="utf-8"))
    corpus = os.path.dirname(os.path.abspath(manifest_path))
    rows = []
    for case in manifest["cases"]:
        path = os.path.join(corpus, case["path"])
        try:
            report = fn(path)
            rows.append({"id": case["id"], "expect": case.get("expect") or "reject",
                         "expected_result": case.get("expected_result"),
                         "expected_checks": case.get("expected_checks") or [],
                         "result": report["result"], "checks": report["checks"]})
        except Exception as exc:                       # a crash is a failure, not a skip
            rows.append({"id": case["id"], "expect": case.get("expect") or "reject",
                         "expected_result": case.get("expected_result"),
                         "expected_checks": case.get("expected_checks") or [],
                         "result": "ERROR", "checks": {},
                         "error": type(exc).__name__ + ": " + str(exc)})
    with open(out_path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\\n")
    print("PROBE ok=1 cases=" + str(len(rows)) +
          " blocked=" + ",".join(FORBIDDEN))

main()
'''
    return body.replace("__FORBIDDEN__", repr(FORBIDDEN))


def run_blocked(tmp):
    """Run the probe outside the repository with this project unimportable."""
    probe = os.path.join(tmp, "probe.py")
    with open(probe, "w", encoding="utf-8") as f:
        f.write(blocked_probe_source())
    out = os.path.join(tmp, "rows.jsonl")
    env = {"PATH": os.environ.get("PATH", ""), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
    env = {k: v for k, v in env.items() if v}
    r = subprocess.run([sys.executable, "-I", probe, IVERIFY, MANIFEST, out],
                       cwd=tmp, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if r.returncode != 0:
        raise RuntimeError("the independent process failed: %s\n%s" % (r.stdout, r.stderr))
    rows = [json.loads(l) for l in open(out, encoding="utf-8") if l.strip()]
    return rows, (r.stdout.strip().splitlines() or [""])[-1]


def run_vectors_blocked(tmp):
    """The vector-file check, also in an isolated process where the project is blocked."""
    probe = os.path.join(tmp, "probe_vectors.py")
    with open(probe, "w", encoding="utf-8") as f:
        f.write('''
import runpy, sys
FORBIDDEN = %r
class _Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in FORBIDDEN:
            raise ImportError("blocked: %%s" %% name)
        return None
sys.meta_path.insert(0, _Block())
for n in FORBIDDEN:
    sys.modules[n] = None
mod = runpy.run_path(sys.argv[1])
sys.exit(mod["main"](sys.argv[2:]))
''' % (FORBIDDEN,))
    r = subprocess.run([sys.executable, "-I", probe, VCHECK, "--json"],
                       cwd=tmp, env={"PATH": os.environ.get("PATH", "") if os.environ.get("PATH") else "",
                                     }, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    payload = None
    for line in r.stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                payload = json.loads(line)
            except ValueError:
                pass
    return r.returncode, payload, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""


def grade(rows, mapping):
    """Apply the corpus's own rules; a pass must name a check the manifest expects.

    `expect=accept` cases must not be refused. Every other case must be refused *and*
    name at least one check the manifest lists - a refusal for an unrelated reason is
    the corpus's own definition of not passing.
    """
    out = []
    for r in rows:
        expect = r["expect"]
        want = set(r["expected_checks"] or [])
        named, unmapped = [], []
        for sid in want:
            vs = mapping.get(sid, [])
            if not vs:
                unmapped.append(sid)
            for v in vs:
                if r["checks"].get(v) == "FAIL":
                    named.append("%s->%s" % (sid, v))
        if expect == "accept":
            ok = r["result"] != "FAIL"
            why = "accepted (result %s, the manifest expects %s)" % (r["result"], r["expected_result"])
        elif r["result"] != "FAIL":
            ok, why = False, "did not refuse (result %s)" % r["result"]
        elif named:
            ok, why = True, "refused, naming %s" % ", ".join(sorted(named))
        elif unmapped:
            ok, why = False, ("refused, but the expected check is outside this implementation (%s)"
                              % ", ".join(sorted(unmapped)))
        else:
            # Round 75: case 44 refuses on the declared-count rule, which the check map
            # files under S2, while the manifest lists S12. Recorded as its own verdict -
            # naming a check the manifest does not ask for is not a pass, and it is not
            # "cannot judge" either.
            elsewhere = [sid for sid, vs in sorted(mapping.items())
                         if sid not in want and any(r["checks"].get(v) == "FAIL" for v in vs)]
            if elsewhere:
                ok, why = False, ("refused under %s, but the manifest asks for %s"
                                  % (", ".join(elsewhere), ", ".join(sorted(want)) or "none"))
            else:
                ok, why = False, "refused, but named no expected check"
        out.append({"id": r["id"], "expect": expect, "expected_result": r["expected_result"],
                    "expected_checks": sorted(want), "result": r["result"],
                    "named": sorted(named), "unmapped": sorted(unmapped),
                    "ok": ok, "why": why})
    return out


def build():
    tmp = tempfile.mkdtemp(prefix="indproof-")
    audits = [audit_file(IVERIFY), audit_file(VCHECK)]
    mapping = parse_check_map()
    rows, marker = run_blocked(tmp)
    graded = grade(rows, mapping)
    vec_rc, vec_payload, vec_marker = run_vectors_blocked(tmp)
    passed = sum(1 for g in graded if g["ok"])
    # In scope = every check the case's expectation rests on has a counterpart here.
    # This is the only denominator against which "it agrees" means anything.
    in_scope = sum(1 for g in graded if not g["unmapped"])
    passed_in_scope = sum(1 for g in graded if g["ok"] and not g["unmapped"])
    return {
        "format": "uibc-core/independent-grade/1",
        "generated_by": "tools/independent_grading.py",
        "audit": {"files": audits,
                  "clean": all(a["clean"] for a in audits),
                  "forbidden": list(FORBIDDEN),
                  "allowed_third_party": sorted(ALLOWED_THIRD_PARTY)},
        "process": {"isolated": True, "marker": marker,
                    "note": "python -I, cwd outside the repository, import blocker installed"},
        "check_map": {k: v for k, v in sorted(mapping.items())},
        "vectors": {"path": os.path.relpath(VECTORS, ROOT).replace("\\", "/"),
                    "exit": vec_rc, "ok": vec_rc == 0, "marker": vec_marker},
        "summary": {"cases": len(graded), "passed": passed,
                    "in_scope": in_scope, "passed_in_scope": passed_in_scope,
                    "unnamed": sum(1 for g in graded if not g["ok"] and g["unmapped"]),
                    "refused_under_another_check": sum(1 for g in graded
                                                       if g["why"].startswith("refused under")),
                    "failed": sum(1 for g in graded if not g["ok"] and not g["unmapped"]
                                  and not g["why"].startswith("refused under")),
                    },
        "cases": graded,
    }


def render_md(doc):
    s = doc["summary"]
    lines = ["# Independent grading of the published corpus", "",
             "Generated by `tools/independent_grading.py --write`. Do not edit by hand.", "",
             "## What ran where", "",
             "| file | sha256 | imports | clean |", "|---|---|---|---|"]
    for a in doc["audit"]["files"]:
        kinds = ", ".join(sorted({r["kind"] for r in a["imports"]}))
        lines.append("| `%s` | `%s…` | %s | %s |" % (a["path"], a["sha256"][:16], kinds,
                                                     "yes" if a["clean"] else "**NO**"))
    lines += ["", "The process that produced the grades: %s." % doc["process"]["marker"],
              "It ran with `python -I`, outside the repository, with an import blocker that",
              "raises for `%s`." % ", ".join(doc["audit"]["forbidden"]), "",
              "## Readings", "",
              "- cases graded: **%d / %d** passed" % (s["passed"], s["cases"]),
              "- in scope (every expected check has a counterpart here): **%d**, of which **%d** passed"
              % (s["in_scope"], s["passed_in_scope"]),
              "- refused but the expected check is outside this implementation: %d" % s["unnamed"],
              "- refused under a check the manifest does not ask for: %d" % s["refused_under_another_check"],
              "- refused named no expected check, or was accepted where refusal was required: %d" % s["failed"],
              "- vector file check (`%s`): exit %d" % (doc["vectors"]["path"], doc["vectors"]["exit"]),
              "", "## Cases", "",
              "| case | expect | result | ok | why |", "|---|---|---|---|---|"]
    for c in doc["cases"]:
        lines.append("| %s | %s | %s | %s | %s |" % (c["id"], c["expect"], c["result"],
                                                    "yes" if c["ok"] else "no", c["why"]))
    lines += ["", "## What this does not claim", "",
              "The check map in `independent_verifier/CHECK-MAP.md` covers S1-S8 only; S0 and",
              "S9-S19 have no counterpart here. A case whose expectation rests on one of those",
              "is reported as `unnamed`, not counted as a pass. This is a grading of the corpus",
              "by a second implementation, not a claim that the second implementation is complete,",]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="write docs/independent-grade.json and md")
    ap.add_argument("--gate", action="store_true", help="fail if the recorded pass count drops")
    ap.add_argument("--json", action="store_true", help="print the document")
    args = ap.parse_args(argv)

    if args.gate:
        doc = build()
        if not doc["audit"]["clean"]:
            bad = [a["path"] for a in doc["audit"]["files"] if not a["clean"]]
            print("INDEPENDENT FAIL: project imports found in %s" % ", ".join(bad))
            return 2
        if not doc["vectors"]["ok"]:
            print("INDEPENDENT FAIL: the vector check exited %d in the blocked process"
                  % doc["vectors"]["exit"])
            return 2
        recorded = {}
        if os.path.exists(OUT_JSON):
            recorded = json.load(open(OUT_JSON, encoding="utf-8")).get("summary", {})
        if doc["summary"]["passed"] < recorded.get("passed", 0):
            print("INDEPENDENT FAIL: %d cases pass now, %d were recorded"
                  % (doc["summary"]["passed"], recorded.get("passed", 0)))
            return 2
        print("INDEPENDENT OK: %d/%d cases, audit clean, vectors exit 0"
              % (doc["summary"]["passed"], doc["summary"]["cases"]))
        return 0

    doc = build()
    if args.write:
        with open(OUT_JSON, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
            f.write("\n")
        with open(OUT_MD, "w", encoding="utf-8") as f:
            f.write(render_md(doc))
        print("written: %s" % OUT_JSON)
        print("written: %s" % OUT_MD)
    if args.json or not args.write:
        print(json.dumps(doc["summary"], ensure_ascii=False))
        print("audit clean=%s  vectors exit=%d  process=%s"
              % (doc["audit"]["clean"], doc["vectors"]["exit"], doc["process"]["marker"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
