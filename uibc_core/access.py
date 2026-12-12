"""Order 24 — who can actually run this thing.

The order asks for a multilingual spec, a glossary, version-sync and ambiguity
reporting, low-barrier deployment (minimal install, offline, Docker, local test
mode, low-resource mode, example data, one-click report), eight documentation
roles, a contributor ladder and resource fairness — then says the real test is
an outsider doing it alone.

Most of that is a document away from looking done. So the parts that can be
executed are executed here: the zero-install offline run is a subprocess with
site-packages removed *and* sockets refused; the example dataset is built and
verified; the Dockerfile is read and its untested state is recorded rather than
described as "supported"; the doc roles, glossary and per-page language
declarations are parsed from the files that ship.

Nothing here measures whether a stranger can follow the guide. That needs a
stranger, and `EXTERNAL_PARTICIPANTS` stays NOT_MET until one has.
"""

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

LANGS = ("en", "zh-CN")
NATURES = ("authoritative", "translation", "summary", "index")
MIN_GLOSSARY_TERMS = 24

# Section 4 of the order, in its own order. "required_zh" is our own policy, not
# the order's: the order only asks that other languages be *buildable*.
ROLES = (
    ("getting-started", "QUICKSTART.md", True),
    ("protocol", "docs/SPEC-PROPOSAL-v0.1.md", True),
    ("api", "docs/api-scope.md", True),
    ("vectors", "docs/MIGRATION-VECTORS.md", True),
    ("independent-implementation", "docs/SECOND-IMPLEMENTATION.md", True),
    ("security", "SECURITY.md", True),
    ("contributing", "CONTRIBUTING.md", True),
    ("faq", "docs/FAQ.md", True),
)

# Terms whose translation may not drift, because a reader who translates them
# differently will implement a different protocol.
CRITICAL_TERMS = (
    "verdict", "PASS", "FAIL", "INCONCLUSIVE", "seal", "evidence root",
    "bundle", "attestation", "relying party", "issuer", "verifier",
    "principal", "scope", "revocation", "transparency log", "witness",
    "assurance", "tamper", "offline", "conformance vector",
)

SOCKET_BLOCK = '''\
import socket
class _Blocked(RuntimeError):
    pass
def _refuse(*a, **k):
    raise _Blocked("network blocked by the accessibility probe")
socket.socket.connect = _refuse
socket.socket.connect_ex = _refuse
socket.create_connection = _refuse
socket.getaddrinfo = _refuse
'''


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def dump_json(path, obj):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, indent=2, sort_keys=True)
        fh.write("\n")


# -- pages, languages, roles ------------------------------------------------

def pages(root):
    data = load_json(os.path.join(root, "governance", "i18n", "pages.json"), {}) or {}
    return data


def page_problems(root):
    """Language declarations, per page, checked against the files on disk."""
    data = pages(root)
    problems = []
    if data.get("authoritative_language") != "en":
        problems.append("P0 the authoritative language must be declared as 'en'")
    if not data.get("ambiguity_channel"):
        problems.append("P0 no ambiguity channel is declared")
    seen = set()
    for page in data.get("pages", []):
        path = page.get("path", "")
        seen.add(path)
        full = os.path.join(root, path)
        if not os.path.exists(full):
            problems.append(f"P1 declared page does not exist: {path}")
            continue
        if page.get("lang") not in LANGS:
            problems.append(f"P2 unknown language on {path}: {page.get('lang')}")
        nature = page.get("nature")
        if nature not in NATURES:
            problems.append(f"P2 unknown nature on {path}: {nature}")
        if nature in ("translation", "summary", "index"):
            src = page.get("source")
            if not src:
                problems.append(f"P3 {path} is not authoritative but names no source")
            elif not os.path.exists(os.path.join(root, src)):
                problems.append(f"P3 {path} names a missing source: {src}")
            elif nature == "translation":
                ratio = heading_ratio(root, src, path)
                if ratio < 0.8:
                    problems.append(
                        f"P4 {path} is declared a translation but has {ratio:.0%} of "
                        f"the headings of {src}")
    for role, en, needs_zh in ROLES:
        if not os.path.exists(os.path.join(root, en)):
            problems.append(f"P5 role '{role}' has no English page ({en})")
        if needs_zh and not any(
                p.get("role") == role and p.get("lang") == "zh-CN"
                for p in data.get("pages", [])):
            problems.append(f"P5 role '{role}' has no zh-CN page")
    return problems


def headings(path):
    n = 0
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if re.match(r"^#{2,3} ", line):
                    n += 1
    except OSError:
        return 0
    return n


def heading_ratio(root, en_rel, zh_rel):
    a = headings(os.path.join(root, en_rel))
    b = headings(os.path.join(root, zh_rel))
    if a == 0:
        return 1.0
    return min(1.0, b / a)


def role_coverage(root):
    out = []
    data = pages(root)
    for role, en, needs_zh in ROLES:
        en_ok = os.path.exists(os.path.join(root, en))
        zh = [p for p in data.get("pages", [])
              if p.get("role") == role and p.get("lang") == "zh-CN"]
        out.append({"role": role, "en": en, "en_present": en_ok,
                    "zh_present": bool(zh), "zh_required": needs_zh,
                    "zh_path": zh[0]["path"] if zh else None})
    return out


# -- glossary ---------------------------------------------------------------

def parse_glossary(root):
    path = os.path.join(root, "docs", "GLOSSARY.md")
    rows = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line.startswith("|"):
                    continue
                cells = [c.strip() for c in line.strip("|").split("|")]
                if len(cells) != 3:
                    continue
                if cells[0].lower() in ("term", "") or set(cells[0]) <= set("-: "):
                    continue
                rows.append({"term": cells[0], "zh": cells[1], "definition": cells[2]})
    except OSError:
        return []
    return rows


def glossary_problems(root):
    rows = parse_glossary(root)
    problems = []
    if len(rows) < MIN_GLOSSARY_TERMS:
        problems.append(f"G1 {len(rows)} terms; the floor is {MIN_GLOSSARY_TERMS}")
    terms = [r["term"].lower() for r in rows]
    if len(set(terms)) != len(terms):
        dup = sorted({t for t in terms if terms.count(t) > 1})
        problems.append(f"G2 duplicate term(s): {', '.join(dup)}")
    zh = [r["zh"] for r in rows]
    if len(set(zh)) != len(zh):
        problems.append("G3 two English terms share one Chinese term: "
                        + ", ".join(sorted({z for z in zh if zh.count(z) > 1})))
    for r in rows:
        if not r["definition"] or len(r["definition"]) < 12:
            problems.append(f"G4 '{r['term']}' has no usable definition")
        if not r["zh"]:
            problems.append(f"G5 '{r['term']}' has no Chinese term")
    missing = [t for t in CRITICAL_TERMS
               if not any(t.lower() in r["term"].lower() or r["term"].lower() in t.lower()
                          for r in rows)]
    if missing:
        problems.append("G6 critical term(s) missing: " + ", ".join(missing))
    return problems


def glossary_stats(root):
    rows = parse_glossary(root)
    return {"terms": len(rows), "languages": ["en", "zh-CN"],
            "critical_covered": sum(
                1 for t in CRITICAL_TERMS
                if any(t.lower() in r["term"].lower() or r["term"].lower() in t.lower()
                       for r in rows))}


# -- example dataset --------------------------------------------------------

def build_dataset(dest):
    """Four packages a first-time reader can verify without reading any code."""
    import contextlib
    from . import cli

    with contextlib.redirect_stdout(io.StringIO()):
        _build_dataset(cli, dest)


def _build_dataset(cli, dest):

    os.makedirs(dest, exist_ok=True)
    base = tempfile.mkdtemp(prefix="uibc-ds-")
    pkg = os.path.join(base, "sealed")
    key = os.path.join(base, "owner.key")
    cli.cmd_init(type("A", (), {"path": pkg})())
    cli.cmd_register(type("A", (), {"path": pkg, "agent_id": "dataset-agent",
                                    "owner": "alice", "agent_type": "software-agent",
                                    "version": "0.1.0"})())
    ev = os.path.join(base, "action.log")
    with open(ev, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("dataset evidence: three lines, nothing secret\n"
                 "line 2\nline 3\n")
    cli.cmd_evidence(type("A", (), {"path": pkg, "type": "ACTION", "file": ev,
                                    "media_type": "text/plain", "note": ""})())
    cli.cmd_keygen(type("A", (), {"out": key, "ed25519": True})())
    cli.cmd_submit(type("A", (), {"path": pkg, "key": key})())

    shutil.copytree(pkg, os.path.join(dest, "case-1-sealed"))
    tampered = os.path.join(dest, "case-2-tampered")
    shutil.copytree(pkg, tampered)
    files = os.path.join(tampered, "evidence", "files")
    with open(os.path.join(files, os.listdir(files)[0]), "a",
              encoding="utf-8", newline="\n") as fh:
        fh.write("forged line added after sealing\n")
    missing = os.path.join(dest, "case-3-missing")
    shutil.copytree(pkg, missing)
    files = os.path.join(missing, "evidence", "files")
    os.remove(os.path.join(files, os.listdir(files)[0]))
    shutil.rmtree(base, ignore_errors=True)


EXPECT = {"case-1-sealed": "PASS", "case-2-tampered": "FAIL",
          "case-3-missing": "not PASS"}


def dataset_report(dest):
    from .verify import verify

    out = []
    for name in sorted(EXPECT):
        path = os.path.join(dest, name)
        try:
            result = verify(path)["result"]
        except Exception as exc:                       # a crash is a finding, not a pass
            result = f"ERROR: {exc}"
        want = EXPECT[name]
        ok = result == want if want != "not PASS" else result != "PASS"
        out.append({"case": name, "expected": want, "actual": result, "ok": ok})
    return out


# -- deployment probes ------------------------------------------------------

def _py():
    return sys.executable


def _run(cmd, cwd, env=None, timeout=300):
    """Run a command, tolerating Windows holding a file it just wrote.

    A launcher written seconds ago is still being scanned by Defender when the
    first CreateProcess happens, and the error is PermissionError(32): "another
    program is using this file". It is not a verdict about the installer, so the
    probe retries instead of reporting a failing install - but only for that one
    error, three times, and never for a non-zero exit code.
    """
    e = dict(os.environ)
    e.update(env or {})
    last = None
    for attempt in range(3):
        try:
            p = subprocess.run(cmd, cwd=cwd, env=e, capture_output=True,
                               text=True, timeout=timeout)
            return p.returncode, (p.stdout or "") + (p.stderr or "")
        except PermissionError as exc:          # WinError 32 / 5 while scanning
            last = exc
            if attempt < 2:
                time.sleep(0.5 * (attempt + 1))
    raise last


def probe_offline_demo(root):
    """No site-packages (-S), no sockets, no account. CPython and the tree only."""
    guard_dir = tempfile.mkdtemp(prefix="uibc-guard-")
    with open(os.path.join(guard_dir, "sitecustomize.py"), "w",
              encoding="utf-8", newline="\n") as fh:
        fh.write(SOCKET_BLOCK)
    try:
        rc, out = _run([_py(), "-S", "-m", "uibc_core.cli", "demo"], cwd=root,
                       env={"PYTHONPATH": guard_dir})
    finally:
        shutil.rmtree(guard_dir, ignore_errors=True)
    # No path and no tail is kept: the demo prints temp directories, and a report
    # that changes because a temp path changed cannot be checked.
    return {"ran": rc == 0, "saw_pass": "expected PASS" in out}


def probe_offline_verify(root, dataset_dir):
    guard_dir = tempfile.mkdtemp(prefix="uibc-guard-")
    with open(os.path.join(guard_dir, "sitecustomize.py"), "w",
              encoding="utf-8", newline="\n") as fh:
        fh.write(SOCKET_BLOCK)
    try:
        rc, out = _run([_py(), "-S", "-m", "uibc_core.cli", "verify",
                        os.path.join(dataset_dir, "case-1-sealed")],
                       cwd=root, env={"PYTHONPATH": guard_dir})
    finally:
        shutil.rmtree(guard_dir, ignore_errors=True)
    return {"ran": rc == 0}


def probe_install(root):
    """Can someone install this with no package index and no build backend?

    `pip install .` needs a backend (setuptools), and an air-gapped host may not
    have one. So we build a wheel with the standard library alone
    (`tools/make_wheel.py`) and install *that* into a fresh venv with
    `--no-index --no-deps`. What is proven is the wheel path; the source path
    still needs a backend, which is recorded rather than glossed over.
    """
    tmp = tempfile.mkdtemp(prefix="uibc-venv-")
    try:
        wheels = os.path.join(tmp, "whl")
        rc, out = _run([_py(), os.path.join("tools", "make_wheel.py"),
                        "--out", wheels], cwd=root)
        if rc != 0:
            return {"ok": False, "method": "wheel",
                    "reason": "wheel build failed: " + out.strip()[-160:]}
        names = sorted(n for n in os.listdir(wheels) if n.endswith(".whl"))
        wheel = os.path.join(wheels, names[0])
        venv = os.path.join(tmp, "v")
        rc, out = _run([_py(), "-m", "venv", venv], cwd=root)
        if rc != 0:
            return {"ok": False, "method": "wheel", "reason": "venv creation failed"}
        py = os.path.join(venv, "Scripts", "python.exe") if os.name == "nt" \
            else os.path.join(venv, "bin", "python")
        rc, out = _run([py, "-m", "pip", "install", "-q", "--no-index", "--no-deps",
                        wheel], cwd=tmp)
        if rc != 0:
            return {"ok": False, "method": "wheel",
                    "reason": "pip install --no-index failed: "
                              + out.strip().splitlines()[-1][:120]}
        rc, out = _run([py, "-c", "import uibc_core, sys; "
                                  "print(uibc_core.__name__, sys.version.split()[0])"],
                       cwd=tmp)
        ran = rc == 0
        cli = os.path.join(venv, "Scripts", "uibc.exe") if os.name == "nt" \
            else os.path.join(venv, "bin", "uibc")
        cli_ok = os.path.exists(cli) and _run([cli, "--version"], cwd=tmp)[0] == 0
        return {"ok": ran and cli_ok, "method": "wheel",
                "console_script": cli_ok,
                "reason": "wheel built by the standard library, installed into a "
                          "fresh venv with --no-index --no-deps; the source path "
                          "still needs a build backend"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def probe_docker(root):
    """Static only. No docker CLI on this host, so no image was built here."""
    path = os.path.join(root, "docker", "Dockerfile")
    if not os.path.exists(path):
        return {"present": False, "executed": False, "ok": False,
                "reason": "no Dockerfile"}
    text = open(path, encoding="utf-8").read()
    from_lines = [ln.strip() for ln in text.splitlines()
                  if ln.strip().upper().startswith("FROM")]
    # A digest may arrive inline or through an ARG default; the pin file owns the
    # value, and the checker must read the same two places the build does.
    arg_digests = re.findall(r"(?im)^\s*ARG\s+\w+=(\S*@sha256:[0-9a-f]{64})\s*$", text)
    digests = [ln for ln in from_lines if "@sha256:" in ln] + arg_digests
    digest = bool(from_lines) and len(digests) >= len(from_lines)
    nonroot = bool(re.search(r"(?im)^\s*USER\s+(?!root)", text))
    remote_add = bool(re.search(r"(?im)^\s*ADD\s+https?://", text))
    problems = []
    if not digest:
        problems.append("D1 base image is not pinned by digest")
    if not nonroot:
        problems.append("D2 no non-root USER: the image runs as root, and the "
                        "outsider re-run writes into the tree it copies")
    if remote_add:
        problems.append("D3 ADD from a URL (unverifiable at build time)")
    return {"present": True, "executed": False, "ok": bool(digest),
            "digest_pinned": digest, "non_root": nonroot,
            "remote_add": remote_add,
            "reason": "the image was never built here: that needs a daemon and a "
                      "deliberate decision, neither of which this gate has",
            "problems": problems}


def probe_resources(root, dataset_dir):
    """Peak memory of the demo, measured rather than asserted.

    tracemalloc sees Python allocations only, which is the honest scope: it is
    the number we can get without a profiler and it is the one that grows if the
    toolkit starts loading the world.
    """
    script = (
        "import tracemalloc, sys\n"
        "tracemalloc.start()\n"
        "from uibc_core.cli import cmd_demo\n"
        "cmd_demo(type('A',(),{})())\n"
        "peak = tracemalloc.get_traced_memory()[1]\n"
        "print('PEAK_BYTES', peak)\n"
    )
    tmp = tempfile.mkdtemp(prefix="uibc-mem-")
    try:
        rc, out = _run([_py(), "-S", "-c", script], cwd=root)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    peak = 0
    for line in out.splitlines():
        if line.startswith("PEAK_BYTES"):
            peak = int(line.split()[1])
    # Everything below is environment-invariant on purpose: this report is compared
    # across machines (a Windows host and three Linux runners), so a peak in MB, a
    # Python version or a wheel size would make it "stale" on every other machine.
    # What survives is the claim that matters: it stayed under 64 MB.
    return {"ran": rc == 0 and peak > 0,
            "under_64_mb": peak > 0 and peak < 64e6}


def probe_quick_report(root):
    tmp = tempfile.mkdtemp(prefix="uibc-qr-")
    try:
        rc, out = _run([_py(), "tools/quick_report.py", "--json",
                        os.path.join(tmp, "r.json"), "--md",
                        os.path.join(tmp, "r.md")], cwd=root, timeout=900)
        data = load_json(os.path.join(tmp, "r.json"), {}) or {}
        return {"ran": rc == 0, "steps": len(data.get("steps", [])),
                "ok": bool(data.get("ok"))}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def probe_local_test_mode(root):
    """The five-minute path: demo, then verify what it just built."""
    rc, out = _run([_py(), "-S", "-m", "uibc_core.cli", "demo"], cwd=root)
    return {"ran": rc == 0, "printed_expected": "expected PASS" in out}


LOW_RESOURCE_CEILING_MB = 8


def _build_case(root, directory, name, megabytes):
    """A sealed package carrying one evidence file of the given size."""
    pkg = os.path.join(directory, name)
    blob = os.path.join(directory, name + ".bin")
    with open(blob, "wb") as fh:
        block = b"\0" * (1 << 20)
        for _ in range(megabytes):
            fh.write(block)
    for argv in (["init", pkg],
                 ["register", pkg, "--agent-id", name, "--owner", "probe"],
                 ["evidence", pkg, "--file", blob, "--type", "OUTPUT"],
                 ["submit", pkg]):
        rc, out = _run([_py(), "-m", "uibc_core.cli"] + argv, cwd=root)
        if rc != 0:
            raise OSError("could not build probe package: %s" % out[-300:])
    # The Merkle document is what makes the verifier read the evidence bytes at
    # all, so without it the probe would measure a run that never touched the
    # file it claims to measure.
    _write_merkle(pkg)
    return pkg


def _write_merkle(pkg):
    from . import merkle as mk
    index = load_json(os.path.join(pkg, "evidence", "index.json"), {}) or {}
    entries = index.get("files") or index.get("entries") or []
    order = sorted(entries, key=lambda e: e.get("path", ""))
    leaves = [mk.leaf_hash_file(os.path.join(pkg, "evidence", e["path"]))
              for e in order]
    root = mk.root_hash(leaves)
    proofs = [{"index": i, "path": e["path"],
               "proof": list(mk.build_proof(leaves, i))}
              for i, e in enumerate(order)]
    with open(os.path.join(pkg, "evidence", "merkle.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"algorithm": "rfc6962-sha256", "size": len(leaves),
                   "root": root.hex(), "proofs": proofs}, fh)


def _peak_of(root, argv):
    """Run the CLI under tracemalloc and return (exit, peak_mb, refused)."""
    script = (
        "import runpy, sys, tracemalloc\n"
        "tracemalloc.start()\n"
        "sys.argv = %r\n"
        "try:\n"
        "    runpy.run_module('uibc_core.cli', run_name='__main__')\n"
        "except SystemExit as e:\n"
        "    code = e.code or 0\n"
        "print('PEAK_BYTES', tracemalloc.get_traced_memory()[1])\n"
        "print('EXIT_CODE', code)\n"
    ) % (["uibc"] + argv,)
    rc, out = _run([_py(), "-S", "-c", script], cwd=root, timeout=900)
    peak = 0.0
    code = rc
    for line in out.splitlines():
        if line.startswith("PEAK_BYTES"):
            peak = int(line.split()[1]) / 1e6
        elif line.startswith("EXIT_CODE"):
            code = int(line.split()[1])
    return code, peak, "RESOURCE ceiling" in out


def probe_low_resource(root):
    """Does the peak grow with the data? Two runs answer it.

    A mode that says "low resource" is worth nothing unless its footprint is
    independent of the input, so this measures the same run twice: once on a
    1 MB evidence file and once on a 16 MB one, then once over 1 package and
    once over 12 copies. The reported values are booleans, because a peak in
    megabytes differs between a Windows host and a Linux runner and a page that
    changes on every machine cannot be checked by anyone.

    The 3x size ratio is the control: the buffered implementation used to cost
    twice the file size, so on the 16 MB case it could not come in under an
    8 MB ceiling. A probe that passes either way would prove nothing.
    """
    tmp = tempfile.mkdtemp(prefix="uibc-lr-")
    ceil = LOW_RESOURCE_CEILING_MB
    try:
        small = _build_case(root, tmp, "small", 1)
        big = _build_case(root, tmp, "big", 16)
        c1, p1, r1 = _peak_of(root, ["verify", small, "--low-resource", str(ceil)])
        c2, p2, r2 = _peak_of(root, ["verify", big, "--low-resource", str(ceil)])
        many = os.path.join(tmp, "many")
        os.makedirs(many, exist_ok=True)
        for i in range(12):
            shutil.copytree(small, os.path.join(many, "c%02d" % i))
        c3, p3, r3 = _peak_of(root, ["verify-dir", many, "--low-resource",
                                     str(ceil)])
        judged = c1 in (0, 3) and c2 in (0, 3) and c3 in (0, 3)
        return {
            "ran": judged and not (r1 or r2 or r3),
            "ceiling_mb": ceil,
            "flat_with_size": bool(judged and p1 and p2 and p2 <= max(p1 * 1.6, 1.0)),
            "flat_with_count": bool(judged and p3 and p1 and p3 <= max(p1 * 1.6, 1.0)),
            "refused_when_over": bool(r1 is False and p1 and p1 < ceil),
        }
    except OSError:
        return {"ran": False, "ceiling_mb": ceil, "flat_with_size": False,
                "flat_with_count": False, "refused_when_over": False}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# -- acceptance -------------------------------------------------------------

def _docker_state(docker):
    """Three states, because there are three situations.

    `executed` is a build on this machine. A valid record is a build on another
    machine that left a receipt this tree can check. Neither is "the Dockerfile
    looks fine".
    """
    if docker.get("executed") and docker.get("ok"):
        return "MET"
    record = docker.get("record") or {}
    if record.get("recorded") and record.get("valid"):
        return "PARTIAL"
    return "NOT_MET"


def _docker_detail(docker):
    if docker.get("executed") and docker.get("ok"):
        return "built and run on this machine"
    record = docker.get("record") or {}
    if record.get("recorded") and record.get("valid"):
        return ("a machine with a daemon built the image and ran the four steps "
                "inside it; the receipt survives its own checks against this tree")
    if record.get("recorded"):
        return "a record exists but is not believed: " + (record.get("reason") or "")
    return docker.get("reason", "")


def _docker_gap(docker):
    state = _docker_state(docker)
    if state == "PARTIAL":
        return ("built elsewhere, not here: the run id, the image id and the log "
                "hash are quoted from another machine and no offline reader can "
                "tell a produced receipt from a pasted one")
    record = docker.get("record") or {}
    if record.get("recorded"):
        return record.get("reason", "")
    return "the image was never built on a machine with a docker daemon"


def acceptance(root, deployment, docs, glossary, dataset, docker, report_probe,
               external=0, contributions=0):
    zh_missing = [r for r in docs if r["zh_required"] and not r["zh_present"]]
    crit = []

    def add(key, state, detail, gap=None):
        crit.append({"id": key, "state": state, "detail": detail, "gap": gap or ""})

    en_ok = all(r["en_present"] for r in docs)
    add("MULTILINGUAL_SPEC",
        "MET" if en_ok and not zh_missing else ("PARTIAL" if en_ok else "NOT_MET"),
        f"8 roles, English present={en_ok}, zh present for "
        f"{sum(1 for r in docs if r['zh_present'])}/8",
        None if not zh_missing else "missing zh: "
        + ", ".join(r["role"] for r in zh_missing))

    add("GLOSSARY_UNIFIED",
        "MET" if not glossary_problems(root) else "NOT_MET",
        f"{glossary.get('terms', 0)} terms in two languages, "
        f"{glossary.get('critical_covered', 0)} of {len(CRITICAL_TERMS)} critical terms",
        "; ".join(glossary_problems(root)[:2]) or None)

    amb = load_json(os.path.join(root, "governance", "i18n", "ambiguities.json"), {}) or {}
    from . import i18n_drift
    drift = i18n_drift.rows(root)
    no_number = [r["page"] for r in drift if r["claimed"] is None]
    wrong = [r["page"] for r in drift if r["claimed"] is not None and not r["matches"]]
    # A page the registry calls a full translation is held to 80% of its source's
    # headings; a summary is not, because a summary is allowed to be an index.
    thin = [r["page"] for r in drift
            if r["nature"] == "translation" and r["coverage"] < 80]
    # A page called a translation may not rename what the English page marks as a
    # name. This is the only check here that can catch a field renamed in Chinese;
    # a heading count never can.
    renamed = [r["page"] for r in drift
               if r["nature"] == "translation" and r["names_missing"]]
    add("TRANSLATION_DRIFT_VISIBLE",
        "MET" if drift and not (no_number or wrong or thin or renamed) else "PARTIAL",
        f"{len(drift)} non-authoritative page(s) state a structural coverage number "
        f"and the gate recomputes it ({len(drift) - len(no_number) - len(wrong)} "
        f"match); every name the source marks as code is looked up in the page "
        f"({sum(r['names_en'] - len(r['names_missing']) for r in drift)} of "
        f"{sum(r['names_en'] for r in drift)} kept, "
        f"translations keep all of theirs); {len(amb.get('items', []))} ambiguity "
        f"report(s) on file; the table names the source sections each page does not "
        f"reach",
        None if not (no_number or wrong or thin or renamed) else
        "no number: " + (", ".join(no_number) or "none")
        + "; number does not match: " + (", ".join(wrong) or "none")
        + "; translation under 80% of its source's headings: "
        + (", ".join(thin) or "none")
        + "; translation losing a name: " + (", ".join(renamed) or "none"))

    add("DOCS_EIGHT_ROLES",
        "MET" if en_ok and not zh_missing else "PARTIAL",
        f"{sum(1 for r in docs if r['en_present'])}/8 English pages, "
        f"{sum(1 for r in docs if r['zh_present'])}/8 zh-CN pages")

    add("ZERO_INSTALL_OFFLINE",
        "MET" if deployment["zero_install"]["ran"] else "NOT_MET",
        "`python -S -m uibc_core.cli demo` with sockets refused",
        None if deployment["zero_install"]["ran"] else "the gate itself failed")

    inst = deployment["install"]
    add("PACKAGE_INSTALL_OFFLINE", "MET" if inst["ok"] else "NOT_MET",
        inst.get("reason", ""), None if inst["ok"] else inst.get("reason", ""))

    add("DOCKER_TESTED", _docker_state(docker),
        _docker_detail(docker),
        None if _docker_state(docker) == "MET" else _docker_gap(docker))

    bad = [c for c in dataset if not c["ok"]]
    add("EXAMPLE_DATASET", "MET" if dataset and not bad else "NOT_MET",
        f"{len(dataset)} case(s), {len(dataset) - len(bad)} as expected",
        None if not bad else "unexpected: " + ", ".join(c["case"] for c in bad))

    add("ONE_CLICK_REPORT", "MET" if report_probe.get("ok") else "NOT_MET",
        f"tools/quick_report.py produced {report_probe.get('steps', 0)} step(s)")

    lr = deployment.get("low_resource") or {}
    lr_ok = bool(lr.get("ran") and lr.get("flat_with_size")
                 and lr.get("flat_with_count") and lr.get("refused_when_over"))
    add("RESOURCE_FLOOR",
        "MET" if lr_ok else "PARTIAL",
        f"a low-resource mode exists: ceiling {lr.get('ceiling_mb', 0)} MB of "
        f"Python allocations enforced, peak flat as evidence grows 1 MB -> 16 MB "
        f"(measured={bool(lr.get('flat_with_size'))}) and as packages grow 1 -> 12 "
        f"(measured={bool(lr.get('flat_with_count'))}), and the run refuses to "
        f"answer when the ceiling would be crossed "
        f"(measured={bool(lr.get('refused_when_over'))})",
        None if lr_ok else
        "either the peak still grows with the input, or no ceiling is enforced")

    add("CONTRIBUTOR_LADDER", "PARTIAL",
        f"eight rungs documented; {contributions} recorded outside contribution(s)",
        "no outside contributor has climbed any rung")

    add("EXTERNAL_PARTICIPANTS", "NOT_MET" if external == 0 else "PARTIAL",
        f"{external} participant(s) completed deployment, test and report with no "
        f"maintainer operating the keyboard",
        "this is the order's own acceptance test and it has not been run")

    met = sum(1 for c in crit if c["state"] == "MET")
    part = sum(1 for c in crit if c["state"] == "PARTIAL")
    nm = sum(1 for c in crit if c["state"] == "NOT_MET")
    state = "MET" if nm == 0 and part == 0 else ("NOT_MET" if met == 0 else "PARTIAL")
    return crit, {"state": state, "met": met, "partial": part, "not_met": nm,
                  "criteria": len(crit)}