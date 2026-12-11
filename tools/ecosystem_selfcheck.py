#!/usr/bin/env python
"""The six circular-trust questions from execution order seven, section 3, asked
of this tree and answered honestly -- including "I cannot tell".

The point is not to produce a green list. It is to make the difference between
"we checked" and "we could not check" visible, and to make the second one cost
something. Every check returns PASS, FAIL or UNKNOWN, and UNKNOWN is never
counted as PASS: the summary exits 2 when anything is UNKNOWN, because a
verification that quietly skips half its questions is the failure mode this
execution order is about.

    python tools/ecosystem_selfcheck.py
    python tools/ecosystem_selfcheck.py --json

Exit codes: 0 all six PASS; 1 at least one FAIL; 2 no FAIL but at least one
UNKNOWN (not a pass, and not a failure -- a hole); 3 cannot run here.

What each question is, and why it is asked this way:

1. Core verifies LGD-Eval, which depends on Core's verdict.
2. ORB proves itself with its own test results.
3. AITB proves test assets trustworthy with evidence it generated itself.
4. One maintainer controls several "independent" nodes and they are counted
   as several independent verifiers.
5. Two verifiers share the same code, and are called independent implementations.
6. A report cites original evidence that does not exist or cannot be fetched.

1-3 need the other components in the same workspace. When they are absent this
tool says UNKNOWN and names what would have to be present -- it does not assume
the components are fine because they are out of sight. 4-6 are answerable from
this repository alone, which is why they are implemented rather than described.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"


def git(*args: str) -> str:
    out = subprocess.run(["git", *args], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return out.stdout if out.returncode == 0 else ""


def result(qid: str, state: str, question: str, detail: str, command: str) -> dict:
    return {"id": qid, "question": question, "state": state, "detail": detail, "command": command}


def q1_cycle() -> dict:
    present = [d for d in ("lgd-core", "LGD-Eval", "lgd-eval") if (ROOT / d).exists()]
    if len(present) < 2:
        return result("Q1", UNKNOWN, "Core 验证 LGD-Eval，LGD-Eval 又依赖 Core 的结论",
                      "workspace 里只有 " + (", ".join(present) or "没有评估侧组件") +
                      "；跨仓库循环需要两个仓库同时在树内才能判定", "ls -d lgd-*")
    return result("Q1", UNKNOWN, "Core 验证 LGD-Eval，LGD-Eval 又依赖 Core 的结论",
                  f"发现 {present}，但没有自动的跨仓依赖图解析器；人工判定前记为 UNKNOWN",
                  "ls -d lgd-*")


def q2_orb() -> dict:
    hits = [p for p in ("orb", "ORB", "aitb-bench") if (ROOT / p).exists()]
    if not hits:
        return result("Q2", UNKNOWN, "ORB 用自己的测试结果证明自己正确",
                      "本树不含 ORB；它在本机 D:\\Workbuddy\\00-总控台\\bench，不在可复算范围内", "ls -d orb")
    return result("Q2", UNKNOWN, "ORB 用自己的测试结果证明自己正确",
                  "ORB 存在但本工具没有接入它的报告格式", "ls -d orb")


def q3_aitb() -> dict:
    if not (ROOT / "aitb" / "aitb.py").exists() and not (ROOT / "aitb.py").exists():
        return result("Q3", UNKNOWN, "AITB 用自身生成的证据证明测试资产可信",
                      "本树不含 AITB（在 D:\\Workbuddy\\00-总控台\\bench\\aitb.py，公司机）", "ls aitb")
    return result("Q3", UNKNOWN, "AITB 用自身生成的证据证明测试资产可信",
                  "AITB 存在但本工具未解析其资产清单", "ls aitb")


OPERATOR_RE = re.compile(r"^\|\s*20\d\d-\d\d-\d\d\s*\|\s*(?P<who>[^|]+?)\s*\|", re.MULTILINE)


def q4_nodes() -> dict:
    page = ROOT / "docs" / "EXTERNAL-NODES.md"
    if not page.exists():
        return result("Q4", UNKNOWN, "同一维护者控制多个「独立」节点却被计为多个独立验证者",
                      "找不到节点登记页", "docs/EXTERNAL-NODES.md")
    text = page.read_text(encoding="utf-8")
    rows = [m.group("who").strip() for m in OPERATOR_RE.finditer(text)]
    operators = {re.sub(r"（.*?）|\(.*?\)", "", who).strip() for who in rows}
    if rows and len(operators) < len(rows):
        return result("Q4", FAIL, "同一维护者控制多个「独立」节点却被计为多个独立验证者",
                      f"{len(rows)} 条记录只对应 {len(operators)} 个运营主体：{sorted(operators)}",
                      "docs/EXTERNAL-NODES.md")
    return result("Q4", PASS, "同一维护者控制多个「独立」节点却被计为多个独立验证者",
                  f"{len(rows)} 条记录对应 {len(operators)} 个运营主体（{', '.join(sorted(operators))}）；"
                  f"这是运营主体互异，**不是**与本项目关系互异——那一条只有发起人能定性",
                  "docs/EXTERNAL-NODES.md")


def _file_authors(path: str) -> set[str]:
    out = git("log", "--format=%ae", "--", path)
    return {line.strip().lower() for line in out.splitlines() if line.strip()}


def q5_shared_code() -> dict:
    ref = "uibc_core/verify.py"
    second = "tools/verify-js/verify.mjs"
    if not (ROOT / ref).exists() or not (ROOT / second).exists():
        return result("Q5", UNKNOWN, "两个验证器共享相同代码却被当作独立实现",
                      "找不到两套实现中的一个", f"{ref} / {second}")
    a, b = _file_authors(ref), _file_authors(second)
    shared = a & b
    if shared:
        return result("Q5", FAIL, "两个验证器共享相同代码却被当作独立实现",
                      f"两套实现的作者集合交集非空（{len(shared)} 个邮箱），"
                      f"所以它是「同一作者的两次实现」，只能记为第三方执行，不能记为独立实现",
                      f"git log --format=%ae -- {ref} {second}")
    return result("Q5", PASS, "两个验证器共享相同代码却被当作独立实现",
                  "两套实现的作者集合无交集", f"git log --format=%ae -- {ref} {second}")


LINK_RE = re.compile(r"\]\((?P<path>(?:\.\.?/)?[A-Za-z0-9_./-]+\.(?:md|json|txt|py|csv))\)")


def q6_dangling_evidence() -> dict:
    missing: list[str] = []
    checked = 0
    for page in sorted((ROOT / "docs").glob("*.md")):
        text = page.read_text(encoding="utf-8", errors="replace")
        for m in LINK_RE.finditer(text):
            target = m.group("path")
            if target.startswith("http"):
                continue
            candidate = (page.parent / target).resolve()
            checked += 1
            if not candidate.exists():
                missing.append(f"{page.name} -> {target}")
    if missing:
        return result("Q6", FAIL, "报告引用不存在的原始证据",
                      f"{checked} 条相对引用里 {len(missing)} 条指向不存在的文件，"
                      f"例如：{'; '.join(missing[:3])}", "python tools/ecosystem_selfcheck.py")
    return result("Q6", PASS, "报告引用不存在的原始证据",
                  f"{checked} 条相对引用全部指向存在的文件（存在 ≠ 内容对得上，这条只判存在）",
                  "python tools/ecosystem_selfcheck.py")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv[1:])

    checks = [q1_cycle(), q2_orb(), q3_aitb(), q4_nodes(), q5_shared_code(), q6_dangling_evidence()]
    counts = {s: sum(1 for c in checks if c["state"] == s) for s in (PASS, FAIL, UNKNOWN)}
    verdict = FAIL if counts[FAIL] else (UNKNOWN if counts[UNKNOWN] else PASS)

    if args.json:
        print(json.dumps({"verdict": verdict, "counts": counts, "checks": checks},
                         ensure_ascii=False, indent=2))
    else:
        for c in checks:
            print(f"{c['state']:7} {c['id']}  {c['question']}")
            print(f"        {c['detail']}")
            print(f"        依据：{c['command']}")
        print()
        print(f"VERDICT: {verdict}  ({counts[PASS]} pass / {counts[FAIL]} fail / {counts[UNKNOWN]} unknown)")
        if verdict == UNKNOWN:
            print("UNKNOWN 不计为通过：这些问题这里问不出来，换一台有对应组件的机器才能问。")

    return {PASS: 0, FAIL: 1, UNKNOWN: 2}[verdict]


if __name__ == "__main__":
    sys.exit(main(sys.argv))