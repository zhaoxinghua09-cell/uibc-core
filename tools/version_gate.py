#!/usr/bin/env python3
"""版本一致性门禁：包元数据、清单与运行时三处必须同版。

为什么要有这个：2026-11-15 出过 `__version__ = "0.3.0"` 字面量跟着 0.3.1 一起发布的
事故，装到 0.3.1 却报 0.3.0，而当时的验收矩阵把它记成"一致"。这个门禁把同类缺陷
变成构建期红叉：只要 pyproject.toml、server.json（version 与 packages[].version）、
以及安装后 importlib.metadata 报出的版本任一不等，退出码 1。

用法（CI 里先装包再跑本脚本）：
    python -m pip install .
    python tools/version_gate.py
本地不装包也能查静态三处（运行时检查会自动降级为 SKIP 并打印原因）：
    python tools/version_gate.py --static-only
"""
from __future__ import annotations

import argparse
import re as _re2
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def pyproject_version() -> tuple[str, str]:
    txt = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'^version\s*=\s*"([^"]+)"', txt, re.M)
    if m:
        return m.group(1), "pyproject.toml version literal"
    m = re.search(r'^version\s*=\s*\{.*?attr\s*=\s*"([^"]+)"', txt, re.M)
    if m:
        return "attr:" + m.group(1), "pyproject.toml dynamic version"
    raise SystemExit("GATE FAIL: pyproject.toml 里找不到 version")


def manifest_versions() -> list[tuple[str, str]]:
    p = ROOT / "server.json"
    if not p.exists():
        return []
    d = json.loads(p.read_text(encoding="utf-8"))
    out = [("server.json version", d.get("version", ""))]
    for pkg in d.get("packages") or []:
        out.append((f"server.json packages[{pkg.get('identifier')}].version", pkg.get("version", "")))
    return out


def runtime_version(dist_name: str) -> tuple[str, str]:
    try:
        from importlib.metadata import version as v
        return v(dist_name), "importlib.metadata"
    except Exception as e:  # 未安装时降级
        return "", f"unavailable ({type(e).__name__})"

def _locked_refs(wf_dir: pathlib.Path) -> set[str]:
    """Dependencies covered by .github/workflows/actions.lock, as `owner/repo@ref`.

    GitHub Actions workflow lockfiles (GA 2026-10-28) record, for every onboarded
    workflow, the exact commit each readable ref resolved to, including transitive
    dependencies. Official guidance: keep readable refs in the workflow and let the
    lockfile pin the commit — the lockfile supersedes SHA pinning. So a readable
    ref is acceptable here *only* when the lockfile covers it; an uncovered
    floating ref is still a hard failure.
    """
    lock = wf_dir / "actions.lock"
    if not lock.exists():
        return set()
    out: set[str] = set()
    for line in lock.read_text(encoding="utf-8").splitlines():
        m = _re2.match(r"\s{4}'([^']+@[^']+)':", line)
        if m:
            out.add(m.group(1))
    return out


def pin_problems(root: str | None = None, workflows: str | None = None) -> list[str]:
    """Every `uses:` must be pinned — either a full 40-character commit SHA, or a
    readable ref that `.github/workflows/actions.lock` records a commit for.

    `root` and `workflows` exist so a test can hand it a throw-away tree: the rule
    needs to be provable without editing this repository's own workflows.

    A floating tag (@v4, release/v1) not covered by the lockfile runs whatever that
    ref points at today, with this repository's token, and nothing reviews the move.
    Proven in both directions before shipping: a pinned/locked tree passes, one
    uncovered floating line fails with file:line.
    """
    import re as _re

    bad: list[str] = []
    wf_dir = pathlib.Path(workflows) if workflows else None
    probe = pathlib.Path(root) if root else ROOT
    for _ in range(4):
        if wf_dir is not None:
            break
        cand = probe / ".github" / "workflows"
        if cand.is_dir():
            wf_dir = cand
            break
        probe = probe.parent
    if wf_dir is None:
        print("  PIN SKIP: 未找到 .github/workflows（从 ROOT 向上 4 层），钉版规则未生效")
        return bad
    locked = _locked_refs(wf_dir)
    pat = _re.compile(r"uses:\s*([^\s#]+)")
    sha = _re.compile(r"^[^@]+@[0-9a-f]{40}$")
    wf_files = sorted(wf_dir.glob("*.yml")) + sorted(wf_dir.glob("*.yaml"))
    checked = 0
    via_lock = 0
    for p in wf_files:
        for lineno, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            # A pin checker fooled by prose is a pin checker that will one day sign
            # off on an unpinned action. Measured 2026-12-07: a comment reading
            # "the same extra the `test` job uses: without `asn1crypto` …" was
            # parsed as `uses: without`, and the gate failed on a correctly pinned
            # file. Comments are not YAML.
            if line.lstrip().startswith("#"):
                continue
            m = pat.search(line)
            if not m:
                continue
            ref = m.group(1)
            if ref.startswith("./"):
                continue
            checked += 1
            if sha.match(ref):
                continue
            if "@" in ref:
                action_path, ref_name = ref.rsplit("@", 1)
                # normalize sub-path actions (owner/repo/sub@ref) to owner/repo@ref
                parts = action_path.split("/")
                key = "/".join(parts[:2]) + "@" + ref_name
                if key in locked:
                    via_lock += 1
                    continue
            bad.append(
                f"{p.name}:{lineno}: {ref} is neither a 40-character SHA "
                f"nor covered by .github/workflows/actions.lock"
            )
    print(
        f"  PIN CHECK: {len(wf_files)} 个 workflow、{checked} 处 uses 已核；"
        f"lockfile 覆盖 {via_lock} 处可读 ref，未钉/未覆盖 {len(bad)} 处"
    )
    return bad

# Version claims on pages. pyproject, server.json and the runtime agreeing proves the
# code agrees with itself; the number a reader actually cites is the one in a table,
# and that table was never compared. COMPATIBILITY.md carried 0.4.33 next to 0.5.8
# for two versions because of it. Each page added here is one more line.
DOC_VERSION_SOURCES: list[tuple[str, str, str]] = [
    (
        "COMPATIBILITY.md",
        r"^\|\s*1\s*\|\s*uibc-core[^|]*\|[^|]*\|\s*`(\d+\.\d+\.\d+)`",
        "compatibility registry row 1 (uibc-core)",
    ),
]


def doc_version_problems(pv: str, root: pathlib.Path | None = None) -> list[str]:
    """A version on a page must equal the one in pyproject; a page with none is a problem too.

    Missing has to be a failure rather than a skip: the day the table is reformatted,
    a gate that skips becomes a gate that is always green.
    """
    bad: list[str] = []
    base = root or ROOT
    for rel, pat, label in DOC_VERSION_SOURCES:
        p = base / rel
        if not p.exists():
            bad.append(f"{rel}: file is missing, so {label} cannot be checked")
            continue
        found = [
            m.group(1)
            for line in p.read_text(encoding="utf-8").splitlines()
            if (m := re.search(pat, line))
        ]
        if not found:
            bad.append(f"{rel}: no version claim for {label} (the format changed; update DOC_VERSION_SOURCES)")
        for v in found:
            if not pv.startswith("attr:") and v != pv:
                bad.append(f"{rel}: {label} says {v} != pyproject {pv}")
    print(f"  DOC CHECK: {len(DOC_VERSION_SOURCES)} page(s) checked")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--static-only", action="store_true")
    a = ap.parse_args()

    pv, pv_src = pyproject_version()
    checks: list[tuple[str, str]] = [(pv_src, pv)]
    checks += manifest_versions()
    # What the package itself reports. A verifier that stamps a different
    # version into every report than the one it ships under is a fourth place
    # for the same drift, and the one a reader is most likely to quote.
    init = (ROOT / "uibc_core" / "__init__.py").read_text(encoding="utf-8")
    m_init = _re2.search(r'^__version__\s*=\s*"([^"]+)"', init, _re2.M)
    if m_init:
        checks.append(("uibc_core/__init__.py __version__", m_init.group(1)))

    dist = None
    if not pv.startswith("attr:"):
        import re as _re
        m = _re.search(r'^name\s*=\s*"([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), _re.M)
        dist = m.group(1) if m else None
    if dist and not a.static_only:
        rv, how = runtime_version(dist)
        checks.append((f"runtime importlib.metadata({how})", rv))

    if pv.startswith("attr:"):
        print(f"NOTE: version 由 {pv} 提供，静态比对退化为 \"清单==运行时\"")

    problems = []
    ref_label, ref_value = checks[0]
    for label, value in checks[1:]:
        if not value:
            problems.append(f"{label}: 空值（{value!r}）")
            continue
        if value != ref_value and not pv.startswith("attr:"):
            problems.append(f"{label}: {value} != {ref_value} (来自 {ref_label})")
        elif pv.startswith("attr:") and label.startswith("runtime") and value == "0.0.0":
            problems.append(f"{label}: 回退到 0.0.0，说明包未安装或元数据缺失")

    for label, value in checks:
        print(f"  {label:<46} {value or '<empty>'}")

    problems += pin_problems()
    problems += doc_version_problems(pv)

    if problems:
        print("\nGATE FAIL:")
        for p in problems:
            print("  - " + p)
        return 1
    print("\nGATE PASS: 版本来源一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
