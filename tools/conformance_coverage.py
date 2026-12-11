#!/usr/bin/env python3
"""Which verification check does each conformance case exercise — and which
checks have no case at all.

The second half is the point. A coverage table that lists only what you test
invites a reader to assume the rest is covered; publishing the empty cells, with
a reason each, is the cheap way to stop that assumption. Four checks here have
no self-contained case by construction, and this tool names them rather than
quietly leaving them out.

    python tools/conformance_coverage.py            # write conformance/coverage.json
    python tools/conformance_coverage.py --print    # human summary
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
MANIFEST = os.path.join(ROOT, "conformance", "manifest.json")
ORACLE = os.path.join(ROOT, "conformance", "oracle", "expected.json")
INDEX = os.path.join(ROOT, "docs", "EVIDENCE-INDEX.md")
OUT = os.path.join(ROOT, "conformance", "coverage.json")

# Each uncovered check, and why no self-contained package case can state it.
# Kept in code, not in the JSON, so the JSON regenerates byte-for-byte.
EXCLUDED = {
    "S0": "不是检查项：验证器自身抛异常时的兜底条目，无可构造攻击（见 docs/EVIDENCE-INDEX.md 脚注）",
}

UNCOVERED_REASONS = {
    "S9": "需要带外参数（钉住的链头），不在包内，无法由包本身判定；由 head-pinned 模式的篡改基准 M20 与延迟/复跑脚本覆盖",
    "S16": "需要外部 RFC 3161 时间戳 token，不在包内；由 `tools/anchor_tsa.py --verify`（仓内已附 token 与 CA）覆盖",
    "S19": "需要跨包的新鲜度状态（重放/旧序号），单包无法自证；由红队 RT16 与 head-pinned 模式覆盖",
    "S20": "需要验证器侧的撤销/轮换链（包不能自带撤销自己的列表），58 例包语料不覆盖；由 conformance/key-lifecycle/ 的 11 个向量（链作为验证器侧输入，tools/run_key_lifecycle_conformance.py 复跑）与 tests/test_key_lifecycle_s20.py 覆盖，尚无外部复跑",
}


def index_rows(path: str):
    ids = []
    text = open(path, encoding="utf-8").read()
    for line in text.splitlines():
        m = re.match(r"\|\s*(S\d+)\s*\|\s*([^|]+?)\s*\|", line)
        if m:
            ids.append((m.group(1), m.group(2).strip()))
    return ids


def oracle_cases_by_check(path: str):
    """Second suite, same checks.

    `conformance/oracle/expected.json` states, for each hostile package, which
    check a correct verifier must fail first. Those are real cases for the same
    S-numbers, but they are *not* self-contained vectors, so this tool has always
    withheld them from the "uncovered" verdict - correctly. What it did wrong was
    printing the empty cell without saying the other suite exists: a reader saw
    "S9 uncovered" and concluded nobody tests S9. It says both now.
    """
    if not os.path.exists(path):
        return {}
    doc = json.load(open(path, encoding="utf-8"))
    by_check = {}
    for case in doc.get("cases", []):
        check = case.get("expected_first_fail")
        if check:
            by_check.setdefault(check, []).append(case["case"])
    return by_check


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--print", dest="show", action="store_true")
    a = ap.parse_args()

    manifest = json.load(open(MANIFEST, encoding="utf-8"))
    cases = manifest["cases"]
    checks = [(cid, title) for cid, title in index_rows(INDEX) if cid not in EXCLUDED]
    known = [cid for cid, _ in checks]

    by_check = {cid: [] for cid in known}
    unknown = []
    for c in cases:
        for ch in c.get("expected_checks", []):
            if ch in by_check:
                by_check[ch].append(c["id"])
            elif ch not in unknown:
                unknown.append(ch)

    covered = [cid for cid in known if by_check[cid]]
    uncovered = [cid for cid in known if not by_check[cid]]
    oracle_by_check = oracle_cases_by_check(ORACLE)
    oracle_total = sum(len(v) for v in oracle_by_check.values())
    oracle_cases_total = len(json.load(open(ORACLE, encoding="utf-8"))["cases"]) if os.path.exists(ORACLE) else 0
    doc = {
        "format": "uibc-core/conformance-coverage/1",
        "generated_by": "tools/conformance_coverage.py",
        "source": {"manifest": "conformance/manifest.json",
                   "oracle": "conformance/oracle/expected.json",
                   "checks": "docs/EVIDENCE-INDEX.md"},
        "totals": {"cases": len(cases), "checks": len(known),
                   "covered": len(covered), "uncovered": len(uncovered),
                   "oracle_cases": oracle_total,
                   "oracle_cases_total": oracle_cases_total,
                   "oracle_checks": len([cid for cid in known if oracle_by_check.get(cid)])},
        "checks": [{"id": cid, "title": title, "cases": by_check[cid],
                    "oracle_cases": oracle_by_check.get(cid, [])}
                   for cid, title in checks],
        "excluded": [{"id": cid, "reason": why} for cid, why in EXCLUDED.items()],
        "uncovered": [{"id": cid, "title": dict(checks)[cid],
                       "reason": UNCOVERED_REASONS.get(cid, "尚无用例，理由未登记——这是缺口，不是已覆盖"),
                       "oracle_cases": oracle_by_check.get(cid, [])}
                      for cid in uncovered],
        "also_covered_by_oracle": [{"id": cid, "oracle_cases": oracle_by_check[cid]}
                                   for cid in uncovered if oracle_by_check.get(cid)],
    }
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("%s: %d cases, %d/%d checks covered, %d uncovered (%s)"
          % (OUT, len(cases), len(covered), len(known), len(uncovered), ", ".join(uncovered)))
    if oracle_total:
        print("  oracle suite: %d cases, %d of them name a first-failing check (the other %d assert "
              "a verdict without naming one); those name %d of the %d checks"
              % (oracle_cases_total, oracle_total, oracle_cases_total - oracle_total,
                 doc["totals"]["oracle_checks"], len(known)))
        if doc["also_covered_by_oracle"]:
            print("  of the %d checks the package leaves empty, %d have cases there: %s"
                  % (len(uncovered), len(doc["also_covered_by_oracle"]),
                     ", ".join(row["id"] for row in doc["also_covered_by_oracle"])))
    if a.show:
        for cid, title in checks:
            print("  %-4s %-38s %s" % (cid, title[:38], ", ".join(by_check[cid]) or "—"))
    if unknown:
        print("unknown check ids in manifest: %s" % unknown)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
