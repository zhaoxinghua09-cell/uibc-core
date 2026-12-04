"""Seal our own artefact with our own product, then break one byte of it.

Every other reading in this repository is about someone else's release or our
packaging. This one uses the product on the product: take a built wheel, run the
CLI through init / register / evidence / submit, verify it, then flip a single
byte in a copy and verify again. A seal that passes before and after a byte
changes would be a seal worth nothing, and the demo fixtures could not tell you
that - a real 355 KB wheel can.

    python3 tools/seal_own_artifact.py --uibc /tmp/install59/bin/uibc \
        --wheel /tmp/dist59/uibc_core-0.5.9-py3-none-any.whl --write

Exit 0 when the seal passes clean and fails tampered, 1 when either behaviour is
missing, 3 when the CLI is not there to ask.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "SEAL-OWN-ARTIFACT.md"
READING = ROOT / "docs" / "seal-own-artifact.json"


def expectations(clean_rc: int, clean_result: str | None,
                 tampered_rc: int, tampered_result: str | None) -> dict:
    """The whole judgement, pure: two runs, four observations."""
    ok = (clean_rc == 0 and clean_result == "PASS"
          and tampered_rc == 1 and tampered_result == "FAIL")
    if clean_rc != 0 or clean_result != "PASS":
        why = "the seal did not pass on the untouched artefact"
    elif tampered_rc == 0:
        why = "a changed byte still verified - the seal is decoration"
    elif tampered_result != "FAIL":
        why = "the exit code changed but the report did not say FAIL"
    else:
        why = "passes clean, fails on one flipped byte"
    return {"holds": ok, "reason": why,
            "clean": {"exit": clean_rc, "result": clean_result},
            "tampered": {"exit": tampered_rc, "result": tampered_result}}


def _cli(uibc: str, *args: str, cwd: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([uibc, *args], capture_output=True, text=True, cwd=cwd, timeout=600)


def _result(path: pathlib.Path) -> str | None:
    try:
        return json.loads(path.read_text())["result"]
    except Exception:
        return None


def run(uibc: str, wheel: pathlib.Path, out: pathlib.Path) -> dict:
    key = out / "seal.key"
    pkg = out / "pkg"
    tampered_pkg = out / "pkg_tampered"
    for step in (("keygen", "--out", str(key), "--ed25519"),
                 ("init", str(pkg))):
        r = _cli(uibc, *step)
        if r.returncode != 0:
            return {"holds": False, "reason": "setup failed at %s: %s" % (step[0], (r.stderr or r.stdout)[:200])}
    steps = [("register", str(pkg), "--agent-id", "uibc-release", "--owner", "self", "--agent-type", "SERVICE"),
             ("evidence", str(pkg), "--file", str(wheel), "--type", "OUTPUT", "--note", "the wheel we ship"),
             ("submit", str(pkg), "--key", str(key))]
    for step in steps:
        r = _cli(uibc, *step)
        if r.returncode != 0:
            return {"holds": False, "reason": "setup failed at %s: %s" % (step[0], (r.stderr or r.stdout)[:200])}

    clean = _cli(uibc, "verify", str(pkg), "--pubkey", str(key) + ".pub")
    clean_out = out / "clean.json"
    clean_out.write_text(clean.stdout)
    clean_rc, clean_result = clean.returncode, _result(clean_out)

    shutil.copytree(pkg, tampered_pkg)
    evidence = sorted(tampered_pkg.rglob(wheel.name))
    if not evidence:
        return {"holds": False, "reason": "the package does not carry the artefact as evidence"}
    body = bytearray(evidence[0].read_bytes())
    body[len(body) // 2] ^= 0xFF
    evidence[0].write_bytes(bytes(body))

    tampered = _cli(uibc, "verify", str(tampered_pkg), "--pubkey", str(key) + ".pub")
    tampered_out = out / "tampered.json"
    tampered_out.write_text(tampered.stdout)
    tampered_rc, tampered_result = tampered.returncode, _result(tampered_out)

    verdict = expectations(clean_rc, clean_result, tampered_rc, tampered_result)
    failing = []
    try:
        for c in json.loads(tampered_out.read_text()).get("checks") or []:
            if c.get("result") != "PASS":
                failing.append("%s %s: %s" % (c.get("id"), c.get("name"), (c.get("detail") or "")[:120]))
    except Exception:
        pass
    verdict.update({"artefact": wheel.name, "bytes": wheel.stat().st_size, "failing_checks": failing})
    return verdict


def render(v: dict) -> str:
    if "clean" not in v:
        return "# Sealing our own artefact\n\n**%s** - %s.\n" % ("not established", v.get("reason"))
    lines = [
        "# Sealing our own artefact",
        "",
        "**%s** - %s." % ("holds" if v["holds"] else "does not hold", v["reason"]),
        "",
        "| run | exit | reported result |",
        "|---|---|---|",
        "| untouched `%s` (%d B) | %d | %s |" % (v["artefact"], v["bytes"], v["clean"]["exit"], v["clean"]["result"]),
        "| same artefact, one byte flipped | %d | %s |" % (v["tampered"]["exit"], v["tampered"]["result"]),
        "",
    ]
    if v.get("failing_checks"):
        lines += ["## What caught it", ""] + ["- %s" % c for c in v["failing_checks"]] + [""]
    lines += ["## What this establishes, and what it does not", ""]
    if v["holds"]:
        lines += ["It establishes that the seal covers the bytes of a real wheel, not just a "
                  "fixture: the same package passes untouched and fails after a single byte "
                  "changes, with the failing check named.", ""]
    else:
        lines += ["It establishes nothing yet: the expected pair of outcomes did not appear, so "
                  "this run says more about the run than about the seal.", ""]
    lines += ["It does not establish that a stranger can verify it: this ran on our machine with "
              "our own key, and the seed stayed local. It also does not establish that the wheel "
              "is the one on PyPI - no attestation binds the release to the index yet.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--uibc", default="uibc")
    ap.add_argument("--wheel", required=True)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)
    if shutil.which(args.uibc) is None and not pathlib.Path(args.uibc).is_file():
        print("no uibc CLI at %s - cannot judge (exit 3)" % args.uibc)
        return 3
    wheel = pathlib.Path(args.wheel)
    if not wheel.is_file():
        print("no wheel at %s - cannot judge (exit 3)" % wheel)
        return 3
    with tempfile.TemporaryDirectory(prefix="selfseal-") as tmp:
        v = run(args.uibc, wheel, pathlib.Path(tmp))
    print(render(v))
    if args.write:
        PAGE.write_text(render(v), encoding="utf-8")
        READING.write_text(json.dumps(v, indent=2) + "\n", encoding="utf-8")
        print("written: %s, %s" % (PAGE.relative_to(ROOT), READING.relative_to(ROOT)))
    return 0 if v["holds"] else 1


if __name__ == "__main__":
    sys.exit(main())
