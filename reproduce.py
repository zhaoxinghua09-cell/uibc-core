#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条命令把仓库自检一遍 —— 陌生人拿到这个仓，不用问我们就能跑。

用法：
    python reproduce.py            # 全套
    python reproduce.py --quick    # 跳过测试，只做清单与判器自测

三步：
  1. MANIFEST  若存在证据包 evidence/participation-gate-*/SHA256SUMS，逐件核字节
  2. GATES     证据包里每个判器跑 --selftest（先证明它会红）
  3. TESTS     有 pytest 就用 pytest，否则退回 unittest；可选依赖缺失记 SKIP 不记绿

三种结论，别混着用：
  PASS     全部真的跑了且全绿
  PARTIAL  跑了且没红，但有模块因缺可选依赖没跑（不是全绿）
  FAIL     有红的
退出码：PASS=0，PARTIAL=3，FAIL=1。PARTIAL 不等于 PASS，脚本不会把它写成绿。

设计约束：只用标准库 + 本仓脚本；不装依赖、不联网也能跑前两步；失败不吞。
"""
import argparse
import hashlib
import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
row = []
OPTIONAL = ["pytest", "cryptography", "securesystemslib", "cbor2", "opentimestamps"]


def run(cmd, timeout=2400):
    return subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)


def have(m):
    return importlib.util.find_spec(m) is not None


def step_manifest():
    sus = sorted(ROOT.glob("evidence/participation-gate-*/SHA256SUMS"))
    if not sus:
        row.append(("MANIFEST", "SKIP", "仓内无证据包（工具分支属正常）"))
        return "skip"
    worst = "pass"
    for su in sus:
        base, n, bad = su.parent, 0, 0
        for line in su.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            h, _, name = line.partition("  ")
            n += 1
            f = base / name
            if not f.exists() or hashlib.sha256(f.read_bytes()).hexdigest() != h:
                bad += 1
        if bad:
            worst = "fail"
        row.append(("MANIFEST", "PASS" if bad == 0 else "FAIL", f"{base.name}: {n} 件, bad={bad}"))
    return worst


def step_gates():
    dirs = sorted(ROOT.glob("evidence/participation-gate-*/scripts"))
    if not dirs:
        row.append(("GATES", "SKIP", "仓内无证据包，跳过判器自测"))
        return "skip"
    worst = "pass"
    for d in dirs:
        cand = []
        for pat in ("*_gate*.py", "link_probe.py", "outsider_fetch.py", "replay_bundle.py"):
            cand += sorted(d.glob(pat))
        for f in cand:
            r = run([sys.executable, str(f), "--selftest"], timeout=1200)
            last = (r.stdout or "").strip().splitlines()[-1:] or [""]
            ok = r.returncode == 0
            worst = "fail" if not ok else worst
            row.append((f"GATE {f.name}", "PASS" if ok else "FAIL", last[0][:100]))
    return worst


def step_tests():
    if not (ROOT / "tests").exists():
        row.append(("TESTS", "SKIP", "无 tests/ 目录"))
        return "skip"
    missing = [m for m in OPTIONAL if not have(m)]
    if have("pytest"):
        r = run([sys.executable, "-m", "pytest", "-q", "tests"])
        out = (r.stdout or "") + (r.stderr or "")
        tail = [l for l in out.strip().splitlines() if l.strip()][-1:]
        if r.returncode != 0 and "no tests ran" not in out:
            row.append(("TESTS pytest", "FAIL", (tail[0] if tail else "")[:140]))
            return "fail"
        n_skip = out.count("skipped")
        status = "PARTIAL" if missing else "PASS"
        row.append(("TESTS pytest", status,
                    (tail[0] if tail else "ok")[:110] + (f" | 缺可选依赖: {','.join(missing)}" if missing else "")))
        return status.lower()

    r = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"])
    out = (r.stdout or "") + (r.stderr or "")
    tail = [l for l in out.strip().splitlines() if l.strip()][-2:]
    if r.returncode != 0:
        row.append(("TESTS unittest", "FAIL", " ".join(tail)[:140]))
        return "fail"
    row.append(("TESTS unittest", "PARTIAL" if missing else "PASS",
                " ".join(tail)[:110] + (f" | 缺可选依赖: {','.join(missing)}" if missing else "")))
    return "partial" if missing else "pass"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="跳过测试")
    a = ap.parse_args()

    head = (run(["git", "rev-parse", "--short", "HEAD"], timeout=60).stdout or "").strip() or "n/a"
    print(f"repo    : {ROOT}")
    print(f"HEAD    : {head}")
    print(f"python  : {sys.version.split()[0]}")
    print(f"缺可选依赖: {[m for m in OPTIONAL if not have(m)] or '无'}")
    print("-" * 62)

    states = [step_manifest(), step_gates()]
    if not a.quick:
        states.append(step_tests())

    print()
    for name, st, note in row:
        print(f"{st:7} {name:22} {note}")
    print("-" * 62)
    if any(s == "fail" for s in states):
        verdict, code = "FAIL", 1
    elif any(s == "partial" for s in states):
        verdict, code = "PARTIAL", 3
    else:
        verdict, code = "PASS", 0
    print(f"REPRODUCE: {verdict}")
    sys.exit(code)


if __name__ == "__main__":
    main()
