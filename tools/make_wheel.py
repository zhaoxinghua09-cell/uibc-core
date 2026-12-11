"""Build a wheel with nothing but the standard library.

    python tools/make_wheel.py --out dist

Why this exists: `pip install .` needs a build backend (setuptools), and an
air-gapped machine may not have one — which is exactly the machine a
verification toolkit should be usable on. A wheel is a zip with a fixed layout,
so we can write one without a backend at all.

What it does not do: no sdist, no dependency resolution, no version from git.
The version is read from pyproject.toml; the file list is every `.py` under
uibc_core/, which is the whole runtime.
"""

import argparse
import base64
import hashlib
import io
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _pyproject(root):
    text = open(os.path.join(root, "pyproject.toml"), encoding="utf-8").read()
    name = re.search(r'(?m)^name\s*=\s*"([^"]+)"', text).group(1)
    version = re.search(r'(?m)^version\s*=\s*"([^"]+)"', text).group(1)
    requires = re.search(r'(?m)^requires-python\s*=\s*"([^"]+)"', text)
    return name, version, requires.group(1) if requires else ">=3.10"


def _record_hash(data):
    digest = hashlib.sha256(data).digest()
    return "sha256=" + base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def build(root, out_dir):
    name, version, requires = _pyproject(root)
    dist = name.replace("-", "_")
    files = []
    pkg_dir = os.path.join(root, dist)
    for dirpath, _, names in os.walk(pkg_dir):
        if "__pycache__" in dirpath:
            continue
        for n in sorted(names):
            if not n.endswith(".py"):
                continue
            full = os.path.join(dirpath, n)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            files.append((rel, open(full, "rb").read()))

    info = f"{dist}-{version}.dist-info"
    metadata = (
        "Metadata-Version: 2.1\n"
        f"Name: {name}\n"
        f"Version: {version}\n"
        "Summary: UIBC Core reference implementation (wheel built without a backend)\n"
        f"Requires-Python: {requires}\n"
        "License: Apache-2.0\n"
        "\n"
        "Built by tools/make_wheel.py so that a host with no build backend, and no\n"
        "package index, can still install this package.\n"
    )
    wheel = (
        "Wheel-Version: 1.0\n"
        "Generator: uibc make_wheel\n"
        "Root-Is-Purelib: true\n"
        "Tag: py3-none-any\n"
    )
    entry = ("[console_scripts]\n"
             "uibc = uibc_core.cli:main\n"
             "uibc-mcp = uibc_core.mcp_server:main\n"
             "uibc-core = uibc_core.mcp_server:main\n")

    payload = list(files) + [
        (f"{info}/METADATA", metadata.encode()),
        (f"{info}/WHEEL", wheel.encode()),
        (f"{info}/entry_points.txt", entry.encode()),
    ]
    lines = []
    for rel, data in payload:
        lines.append(f"{rel},{_record_hash(data)},{len(data)}")
    lines.append(f"{info}/RECORD,,")
    payload.append((f"{info}/RECORD", ("\n".join(lines) + "\n").encode()))

    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{dist}-{version}-py3-none-any.whl")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel, data in payload:
            zi = zipfile.ZipInfo(rel, date_time=(2020, 1, 1, 0, 0, 0))
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, data)
    with open(path, "wb") as fh:
        fh.write(buf.getvalue())
    return path, len(payload)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"))
    ap.add_argument("--root", default=ROOT)
    args = ap.parse_args(argv)
    path, n = build(args.root, args.out)
    size = os.path.getsize(path)
    print(f"wheel: {path} ({size} bytes, {n} entries)")
    return 0


if __name__ == "__main__":
    sys.exit(main())