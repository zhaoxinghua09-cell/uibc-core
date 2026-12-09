"""Failure register: four levels, seven layers, and one rule that must bite.

The order (§二) says a P0 must stop the related capability from being marked as
fully passing. Written down, that is a sentence anyone can ignore. Here it is a
check: every capability declares which entries gate it, and a capability that
claims PASS while a P0 in its list is not MITIGATED fails the build.

The second rule keeps the register from drifting away from reality: an entry
that names a drill is read back from `governance/drills.json`, and its status
has to agree with what that drill actually recorded. Type "MITIGATED" next to a
drill that came back INCOMPLETE and this tool says so.

    python tools/failure_register.py            # check, print
    python tools/failure_register.py --write    # also rewrite docs/RESILIENCE.md
"""

import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import result_status as rs  # noqa: E402

REGISTER = os.path.join(HERE, "governance", "failure-modes.json")
DRILLS = os.path.join(HERE, "governance", "drills.json")
PAGE = os.path.join(HERE, "docs", "RESILIENCE.md")

STATUSES = ("OPEN", "PARTIAL", "MITIGATED", "ABSENT")
# What a drill's own status permits the register to claim.
ALLOWED = {
    "MITIGATED": ("PASS",),
    "PARTIAL": ("PASS", "INCOMPLETE", "UNKNOWN"),
    "OPEN": ("INCOMPLETE", "UNKNOWN", "FAILED", "BLOCKED"),
    "ABSENT": ("INCOMPLETE", "UNKNOWN", "FAILED", "BLOCKED", "PASS"),
}
CLAIMS = ("PASS", "NOT_CLAIMED")


def load(path=REGISTER):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_drills(path=DRILLS):
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return {d["id"]: d for d in json.load(fh)["drills"]}


def measure(doc, drills):
    entries = doc["entries"]
    by_layer = {}
    for e in entries:
        by_layer[e["layer"]] = by_layer.get(e["layer"], 0) + 1
    p0 = [e for e in entries if e["level"] == "P0"]
    m = {
        "entries": len(entries),
        "by_layer": by_layer,
        "p0_total": len(p0),
        "p0_open": len([e for e in p0 if e["status"] != "MITIGATED"]),
        "p0_ids": [e["id"] for e in p0 if e["status"] != "MITIGATED"],
        "mitigated": len([e for e in entries if e["status"] == "MITIGATED"]),
        "absent": len([e for e in entries if e["status"] == "ABSENT"]),
        "capabilities": len(doc["capabilities"]),
        "capabilities_claimed": len([c for c in doc["capabilities"] if c["claim"] == "PASS"]),
        "drills": drills or {},
    }
    if drills:
        statuses = [d["status"] for d in drills.values()]
        m["drill_aggregate"] = rs.combine(statuses)
        m["drill_pass"] = statuses.count("PASS")
        m["drill_total"] = len(statuses)
        m["drill_median_ms"] = int(statistics.median(
            [d["detect_ms"] for d in drills.values() if d["status"] != "UNKNOWN"] or [0]))
    else:
        m["drill_aggregate"] = "UNKNOWN"
        m["drill_pass"] = m["drill_total"] = 0
        m["drill_median_ms"] = "UNKNOWN"
    return m


def indicators(doc, m):
    """§八's eight antifragility indicators, counted where counting is possible."""
    return [
        ("A1", "故障检测时间（中位）", f"{m['drill_median_ms']} ms",
         "已执行演练的 detect_ms 中位数", "COUNTED"),
        ("A2", "故障恢复时间", "UNKNOWN",
         "演练只记了恢复是否成功，没有记恢复耗时", "UNKNOWN"),
        ("A3", "证据丢失事件", "1", "一次已知的原地覆盖（F-02），无集中台账故不声称 0", "PARTIAL"),
        ("A4", "未授权操作事件", "UNKNOWN",
         "GitHub 组织审计日志未导出（F-16），无法计数", "UNKNOWN"),
        ("A5", "测试结果错误传播事件", "UNKNOWN",
         "无事故台账；只能证明 D3 这道闸生效，不能证明历史上没发生过", "UNKNOWN"),
        ("A6", "未解决重大风险数量（P0）", str(m["p0_open"]),
         "登记表里 status != MITIGATED 的 P0 条目数", "COUNTED"),
        ("A7", "恢复演练成功率", f"{m['drill_pass']} of {m['drill_total']}",
         "drills.json 中 status == PASS 的比例", "COUNTED"),
        ("A8", "独立复核覆盖率", "0",
         "标准矩阵「有复核人」行数为 0，与本轮同一读数", "COUNTED"),
    ]


def check(doc, m, drills):
    problems = []
    seen = set()
    for e in doc["entries"]:
        eid = e["id"]
        if eid in seen:
            problems.append(f"{eid}: duplicate id")
        seen.add(eid)
        for key in ("layer", "level", "failure", "isolation", "status", "detect", "residual"):
            if not str(e.get(key, "")).strip():
                problems.append(f"{eid}: {key} is empty")
        if e.get("level") not in doc["levels"]:
            problems.append(f"{eid}: level {e.get('level')!r} not in {list(doc['levels'])}")
        if e.get("layer") not in doc["layers"]:
            problems.append(f"{eid}: layer {e.get('layer')!r} not in {doc['layers']}")
        if e.get("status") not in STATUSES:
            problems.append(f"{eid}: status {e.get('status')!r} not in {STATUSES}")
        for rel in e.get("evidence", []):
            if not os.path.exists(os.path.join(HERE, rel)):
                problems.append(f"{eid}: evidence path does not exist: {rel}")
        if e.get("level") == "P0" and not e.get("evidence"):
            problems.append(f"{eid}: a P0 with no evidence path is an opinion")
        drill_id = e.get("verified_by")
        if drill_id:
            rec = (drills or {}).get(drill_id)
            if rec is None:
                problems.append(f"{eid}: verified_by {drill_id} has no record in governance/drills.json")
            elif e["status"] not in ALLOWED:
                pass
            elif rec["status"] not in ALLOWED[e["status"]]:
                problems.append(
                    f"{eid}: register says {e['status']} but drill {drill_id} recorded "
                    f"{rec['status']} - the register may not be rosier than the drill")
    for c in doc["capabilities"]:
        if c.get("claim") not in CLAIMS:
            problems.append(f"{c['id']}: claim {c.get('claim')!r} not in {CLAIMS}")
        if not str(c.get("basis", "")).strip():
            problems.append(f"{c['id']}: no basis written")
        gating = [e for e in doc["entries"] if e["id"] in c.get("entries", []) and e["level"] == "P0"]
        if c.get("claim") == "PASS":
            for e in gating:
                if e["status"] != "MITIGATED":
                    problems.append(
                        f"{c['id']}: claims PASS but P0 {e['id']} is {e['status']} "
                        f"(§二: a P0 must stop the capability from being marked as passing)")
        for eid in c.get("entries", []):
            if eid not in seen:
                problems.append(f"{c['id']}: names {eid}, which is not in the register")
    return problems


def render(doc, m, drills):
    lines = [
        "# 反脆弱：故障分级、隔离与恢复演练",
        "",
        "> 本页由 `tools/failure_register.py --write` 生成；改内容请改 "
        "`governance/failure-modes.json`，演练读数来自 `governance/drills.json`。",
        "",
        f"**未解决的 P0：{m['p0_open']} / {m['p0_total']}**"
        + ("（" + "、".join(m["p0_ids"]) + "）" if m["p0_ids"] else ""),
        "",
        f"演练聚合状态：`{m['drill_aggregate']}`（worst-of，"
        f"PASS {m['drill_pass']} / {m['drill_total']}）；"
        f"能力声明：`{m['capabilities_claimed']}` 项标 PASS，"
        f"`{m['capabilities'] - m['capabilities_claimed']}` 项不主张。",
        "",
        "## P0（未解决即禁止相关能力标为完整通过）",
        "",
        "| id | 层 | 故障 | 状态 | 由哪次演练核 |",
        "|---|---|---|---|---|",
    ]
    for e in doc["entries"]:
        if e["level"] != "P0":
            continue
        lines.append(f"| `{e['id']}` | {e['layer']} | {e['failure']} | `{e['status']}` | "
                     f"{e.get('verified_by') or '—'} |")
    lines += ["", "## 全表", "", "| id | 层 | 级 | 故障 | 隔离措施 | 状态 |", "|---|---|---|---|---|---|"]
    for level in ("P0", "P1", "P2", "P3"):
        for e in doc["entries"]:
            if e["level"] == level:
                lines.append(f"| `{e['id']}` | {e['layer']} | {level} | {e['failure']} | "
                             f"{e['isolation']} | `{e['status']}` |")
    lines += ["", "## 八项演练（§六）", "",
              "| # | 场景 | 状态 | 检测 | 恢复结果 | 遗留风险 |", "|---|---|---|---|---|---|"]
    for did in sorted(drills or {}):
        r = drills[did]
        lines.append(f"| {did} | {r['event']} | `{r['status']}` | {r['detect']} | "
                     f"{r['result']} | {r['residual']} |")
    lines += ["", "## 八项反脆弱指标（§八）", "", "| # | 指标 | 值 | 怎么来的 |", "|---|---|---|---|"]
    for iid, item, value, method, _depth in indicators(doc, m):
        lines.append(f"| {iid} | {item} | `{value}` | {method} |")
    lines += ["", "## 能力声明", "", "| id | 能力 | 声明 | 依据 |", "|---|---|---|---|"]
    for c in doc["capabilities"]:
        lines.append(f"| `{c['id']}` | {c['name']} | `{c['claim']}` | {c['basis']} |")
    return "\n".join(lines).rstrip() + "\n"


def main(argv):
    doc = load()
    drills = load_drills()
    m = measure(doc, drills)
    problems = check(doc, m, drills)
    print(f"register:   {m['entries']} entries over {len(m['by_layer'])} layer(s) "
          + " ".join(f"{k}={v}" for k, v in sorted(m["by_layer"].items())))
    print(f"P0:         {m['p0_open']} of {m['p0_total']} not mitigated"
          + (" (" + ", ".join(m["p0_ids"]) + ")" if m["p0_ids"] else ""))
    print(f"statuses:   mitigated={m['mitigated']} absent={m['absent']}")
    print(f"drills:     aggregate={m['drill_aggregate']} pass={m['drill_pass']}/{m['drill_total']} "
          f"median_detect={m['drill_median_ms']} ms")
    ind = indicators(doc, m)
    counted = sum(1 for i in ind if i[4] in ("COUNTED", "PARTIAL"))
    print(f"indicators: {counted} of {len(ind)} with a reading, "
          f"{len(ind) - counted} UNKNOWN (not guessed)")
    print(f"claims:     {m['capabilities_claimed']} of {m['capabilities']} marked PASS")
    if problems:
        for p in problems:
            print("FAIL " + p)
        print(f"\nVERDICT: FAIL ({len(problems)} problem(s))")
        return 1
    if "--write" in argv:
        if drills is None:
            print("REFUSING --write: no governance/drills.json; run "
                  "`python tools/drill_runner.py --write` first")
            return 2
        with open(PAGE, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render(doc, m, drills))
        print(f"\nwritten: {os.path.relpath(PAGE, HERE)}")
    print("\nVERDICT: PASS (a P0 blocks its capability, and every drill-backed "
          "status matches the drill)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))