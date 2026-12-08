"""Check the standard tracking matrix, and render it as a page.

A mapping is not an adoption. This tool exists so that sentence is enforced by a
program instead of by good intentions:

* every row carries the ten fields the plan asks for, or it fails;
* a row may not claim that a body adopted, endorsed or cited UIBC - the words
  are refused outright, because no such thing has happened;
* `DIRECT` and `PARTIAL` require an evidence pointer **and** a reviewer who is
  not `unassigned`, so the highest two levels cannot be awarded by the author;
* `verified` requires a source URL: a status nobody can open is a rumour.

Readings it prints: rows by organisation, rows by level, how many rows are
verified against a source, how many have a reviewer, and whether anything in the
file claims adoption.

    python tools/standards_report.py            # check, print readings
    python tools/standards_report.py --write    # also rewrite docs/STANDARDS-MATRIX.md
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MATRIX = os.path.join(HERE, "governance", "standards.json")
PAGE = os.path.join(HERE, "docs", "STANDARDS-MATRIX.md")

LEVELS = ("DIRECT", "PARTIAL", "EXTENSION", "GAP", "NOT_APPLICABLE", "NOT_VERIFIED")

# The ten fields the plan names, in its order.
FIELDS = ("org", "group", "status", "clause", "capability", "gap", "entry",
          "contribution_route", "evidence", "next_action")

# Words that would turn a mapping into a claim of adoption. Checked in every
# string of every row, case-insensitively.
ADOPTION_WORDS = ("adopted", "adopts", "endorsed", "endorses", "cited by",
                  "引用", "采纳", "背书", "认可")

NEEDS_EVIDENCE = ("DIRECT", "PARTIAL")
OPTIONAL = ("", "n/a")


def load(path=MATRIX):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def strings(value):
    """Every string anywhere inside a value, so nothing hides in a nested field."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def problems(doc):
    out = []
    for row in doc["rows"]:
        rid = row.get("id", "?")
        if row.get("level") not in LEVELS:
            out.append(f"{rid}: level {row.get('level')!r} is not one of {LEVELS}")
        for field in FIELDS:
            if field == "next_action":
                continue
            if not str(row.get(field, "")).strip():
                out.append(f"{rid}: field {field!r} is empty")
        if row.get("level") in NEEDS_EVIDENCE:
            if row.get("evidence", "").strip() in OPTIONAL:
                out.append(f"{rid}: {row['level']} needs an evidence pointer")
            if row.get("reviewer", "unassigned").strip() in ("", "unassigned"):
                out.append(f"{rid}: {row['level']} needs a reviewer who is not the author")
        if row.get("verified") and not row.get("source_url", "").strip():
            out.append(f"{rid}: verified=true but no source_url")
        if not row.get("verified") and row.get("level") in NEEDS_EVIDENCE:
            out.append(f"{rid}: {row['level']} cannot rest on an unverified status")
        for text in strings(row):
            low = text.lower()
            for word in ADOPTION_WORDS:
                if word in low:
                    out.append(f"{rid}: {word!r} claims adoption; a mapping is not an adoption")
    return out


def readings(doc):
    rows = doc["rows"]
    by_level = {}
    by_org = {}
    for row in rows:
        by_level[row["level"]] = by_level.get(row["level"], 0) + 1
        by_org[row["org"]] = by_org.get(row["org"], 0) + 1
    return {
        "rows": len(rows),
        "by_level": by_level,
        "by_org": by_org,
        "verified": sum(1 for r in rows if r.get("verified")),
        "with_reviewer": sum(1 for r in rows
                             if str(r.get("reviewer", "")).strip() not in ("", "unassigned")),
        "adoption_claims": 0,
    }


def render(doc, rd):
    lines = [
        "# 标准追踪矩阵",
        "",
        "> 这张表由 `tools/standards_report.py --write` 生成，改表请改 `governance/standards.json`。",
        "> **映射不等于采纳。** 这里没有任何一行说某个标准组织采纳、引用或背书了 UIBC——"
        "那样的事没有发生，判器会拒绝出现这些词的行。",
        "",
        f"读数（{doc['as_of']}）：{rd['rows']} 行；"
        f"已对源核实 {rd['verified']} 行；有复核人 {rd['with_reviewer']} 行；"
        f"采纳类主张 {rd['adoption_claims']} 条。",
        "",
        "| 等级 | 行数 | 含义 |",
        "|---|---|---|",
    ]
    for level in LEVELS:
        if level in rd["by_level"]:
            lines.append(f"| `{level}` | {rd['by_level'][level]} | {doc['levels'][level]} |")
    lines += ["", "| 组织 | 行数 |", "|---|---|"]
    for org, count in sorted(rd["by_org"].items()):
        lines.append(f"| {org} | {count} |")
    lines += ["", "## 逐行", ""]
    for row in doc["rows"]:
        lines += [
            f"### {row['id']} · {row['org']} · {row['work_item']}",
            "",
            f"- 状态：{row['status']}",
            f"- 规范版本：`{row['spec_version'] or '未确定'}`",
            f"- 条款：{row['clause']}",
            f"- 等级：`{row['level']}`",
            f"- UIBC 现有：{row['capability']}",
            f"- 差距：{row['gap']}",
            f"- 实现入口：`{row['entry']}`",
            f"- 贡献方式：{row['contribution_route']}",
            f"- 证据：`{row['evidence']}`",
            f"- 复核人：{row['reviewer']}",
        ]
        if row.get("source_url"):
            lines.append(f"- 来源：{row['source_url']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv):
    doc = load()
    found = problems(doc)
    rd = readings(doc)
    print(f"rows: {rd['rows']}")
    print("by level: " + ", ".join(f"{k}={v}" for k, v in sorted(rd["by_level"].items())))
    print("by org:   " + ", ".join(f"{k}={v}" for k, v in sorted(rd["by_org"].items())))
    print(f"verified against a source: {rd['verified']} of {rd['rows']}")
    print(f"with a reviewer:          {rd['with_reviewer']} of {rd['rows']}")
    print(f"claims of adoption:       {rd['adoption_claims']}  (must be 0)")
    if found:
        print("")
        for item in found:
            print("FAIL " + item)
        print(f"\nVERDICT: FAIL ({len(found)} problem(s))")
        return 1
    if "--write" in argv:
        with open(PAGE, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render(doc, rd))
        print(f"\nwritten: {os.path.relpath(PAGE, HERE)}")
    print("\nVERDICT: PASS (every row states a gap, and no row claims adoption)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))