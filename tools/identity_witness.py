"""Is the identity field in a competitor's bundle load-bearing, or decoration?

Their own verifier is asked three times about one real artefact: with the
publisher it was built by, with a different repository, and with a different
workflow. If the wrong answers fail, the identity in the certificate is doing
work - a third party (the CA) signed it, and the verifier compares it.

    python3 tools/identity_witness.py --spec docs/identity-witness-spec.json --write

Each row records the exit code and the last line, so the page can quote the
verifier rather than describe it cleanly.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import shlex
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "IDENTITY-ACROSS-ECOSYSTEMS.md"
READING = ROOT / "docs" / "identity-witness.json"


def judge(rows: list[dict]) -> dict:
    """Load-bearing means: the right identity passes and every wrong one fails."""
    ok = [r for r in rows if r.get("expect") == "pass"]
    bad = [r for r in rows if r.get("expect") == "fail"]
    holds = (all(r["exit"] == 0 for r in ok) and ok
             and all(r["exit"] != 0 for r in bad) and bad)
    return {"load_bearing": bool(holds), "rows": rows,
            "right_identity_passed": all(r["exit"] == 0 for r in ok) if ok else False,
            "wrong_identities_refused": all(r["exit"] != 0 for r in bad) if bad else False}


def render(v: dict, subject: str) -> str:
    lines = ["# Is the identity field load-bearing?", "",
             "**%s** - %s" % ("yes" if v["load_bearing"] else "no",
                              "the verifier accepts the publisher that built it and refuses "
                              "a different repository or workflow." if v["load_bearing"]
                              else "at least one wrong identity was accepted, or the right one "
                                   "was refused; nothing can be concluded either way."),
             "", "| claim about the artefact | expected | exit | what the verifier said |",
             "|---|---|---|---|"]
    for r in v["rows"]:
        said = (r.get("last_line") or "").replace("|", "\\|")[:110]
        lines.append("| %s | %s | %d | `%s` |" % (r["name"], r["expect"], r["exit"], said))
    lines += ["", "## Why this matters for us", "",
              "Their identity is inside a certificate signed by a CA, and the verifier "
              "compares it with what the reader asked for. Ours is a string in "
              "`identity.json` that nobody countersigns (`docs/IDENTITY-CLAIM.md`). That is "
              "the gap this page measures - theirs can be wrong and be caught, ours cannot "
              "be wrong because it never claims anything checkable.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--spec", required=True)
    ap.add_argument("--subject", default="sigstore 4.6.0 wheel, PEP 740 bundle")
    ap.add_argument("--page", default=str(PAGE))
    ap.add_argument("--reading", default=str(READING))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--timeout", type=int, default=300)
    args = ap.parse_args(argv)

    spec = json.loads(pathlib.Path(args.spec).read_text())
    for row in spec:
        row["cmd"] = shlex.split(row["cmd"]) if isinstance(row["cmd"], str) else row["cmd"]
        p = subprocess.run(row["cmd"], capture_output=True, text=True, timeout=args.timeout)
        out = ((p.stdout or "") + (p.stderr or "")).strip()
        row["exit"] = p.returncode
        row["last_line"] = out.splitlines()[-1] if out else ""
    v = judge(spec)
    print(render(v, args.subject))
    if args.write:
        pathlib.Path(args.page).write_text(render(v, args.subject), encoding="utf-8")
        pathlib.Path(args.reading).write_text(json.dumps(v, indent=2) + "\n", encoding="utf-8")
        print("written: %s, %s" % (args.page, args.reading))
    return 0 if v["load_bearing"] else 1


if __name__ == "__main__":
    sys.exit(main())
