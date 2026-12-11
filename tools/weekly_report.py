#!/usr/bin/env python
"""The daily and weekly report of execution order eight, section 10 -- generated,
because a report assembled by hand drifts from the ledger within a day.

Every line below is a count over `governance/tasks.json` or over `git log`. Where
the order asks for something no machine can know -- external adoption, commercial
opportunity -- the section is printed as `未登记` with the reason, not omitted and
not filled with a plausible-sounding sentence. An omitted section reads as "there
is nothing to say"; `未登记` reads as "nobody has recorded this", which is the
truth and is actionable.

    python tools/weekly_report.py                       # last 7 days
    python tools/weekly_report.py --since 2026-12-01 --until 2026-12-08
    python tools/weekly_report.py --checks checks.json  # add CI counts

`--checks` takes a file holding the JSON body of a GitHub
`/commits/<sha>/check-runs` response. Without it the CI section prints `未取`
rather than assuming green: this tool runs on machines that cannot always reach
the API, and "assumed" is exactly what section 6 forbids.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LEDGER = ROOT / "governance" / "tasks.json"

UNRECORDED = "未登记"


def load(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def git_commits(root: Path, since: str, until: str) -> list[dict]:
    out = subprocess.run(
        ["git", "-C", str(root), "log", f"--since={since}", f"--until={until} 23:59:59",
         "--date=short", "--pretty=format:%h%x09%ad%x09%s"],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if out.returncode != 0:
        return []
    rows = []
    for line in out.stdout.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            rows.append({"sha": parts[0], "date": parts[1], "subject": parts[2]})
    return rows


def check_counts(checks: dict | None) -> dict:
    if not checks:
        return {"state": "未取"}
    runs = checks.get("check_runs") or []
    counts = {"total": len(runs), "success": 0, "skipped": 0, "failed": 0, "other": 0}
    failed = []
    for r in runs:
        c = (r.get("conclusion") or "").lower()
        if c == "success":
            counts["success"] += 1
        elif c in {"skipped", "neutral"}:
            counts["skipped"] += 1
        elif c in {"failure", "timed_out", "cancelled", "action_required", "startup_failure"}:
            counts["failed"] += 1
            failed.append(r.get("name", "?"))
        else:
            counts["other"] += 1
    counts["failed_names"] = failed
    counts["state"] = "取到"
    return counts


def top_five(tasks: list[dict]) -> list[dict]:
    """Section 10 asks for at most five priorities for next week. P0 first, then
    the ones that are furthest from accepted but not blocked-on-nobody."""
    prio = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
    open_tasks = [t for t in tasks if t.get("status") != "ACCEPTED"]
    open_tasks.sort(key=lambda t: (prio.get(t.get("priority"), 9), t.get("task_id", "")))
    return open_tasks[:5]


def build(tasks: list[dict], commits: list[dict], checks: dict | None,
          since: str, until: str) -> dict:
    by_status: dict[str, int] = {}
    for t in tasks:
        by_status[t.get("status", "?")] = by_status.get(t.get("status", "?"), 0) + 1

    blocked = sorted(t["task_id"] for t in tasks if t.get("status") == "BLOCKED")
    awaiting = sorted(t["task_id"] for t in tasks
                      if (t.get("approval") or {}).get("state") == "requested")
    accepted = sorted(t["task_id"] for t in tasks if t.get("status") == "ACCEPTED")
    verified = sorted(t["task_id"] for t in tasks if t.get("status") == "VERIFIED")
    independent = [t["task_id"] for t in tasks
                   if (t.get("approval") or {}).get("state") == "approved"
                   and (t.get("approval") or {}).get("by")
                   and (t.get("approval") or {}).get("by") != t.get("owner")]

    return {
        "window": {"since": since, "until": until},
        "commits": commits,
        "checks": check_counts(checks),
        "status": by_status,
        "blocked": blocked,
        "awaiting": awaiting,
        "accepted": accepted,
        "verified": verified,
        "independent": independent,
        "next": top_five(tasks),
    }


def render(report: dict) -> str:
    w = report["window"]
    lines = [f"# UIBC 项目报告  {w['since']} → {w['until']}", ""]

    lines += ["## 每日（令八 §10）", ""]
    c = report["commits"]
    lines.append(f"- 新增提交：{len(c)}")
    for row in c[:10]:
        lines.append(f"  - `{row['sha']}` {row['date']} {row['subject']}")
    if len(c) > 10:
        lines.append(f"  - ……其余 {len(c) - 10} 条见 `git log`")

    ck = report["checks"]
    if ck["state"] == "未取":
        lines.append("- CI 状态：未取（没有 --checks，且不假设为绿）")
    else:
        lines.append(f"- CI 状态：{ck['total']} 项——success={ck['success']} skipped={ck['skipped']}"
                     f" failed={ck['failed']} other={ck['other']}")
        if ck["failed_names"]:
            lines.append("  - 失败：" + ", ".join(ck["failed_names"]))
    lines.append(f"- 测试失败：{ck['failed'] if ck['state'] == '取到' else '未取'}")
    lines.append(f"- 未开始任务（可作为新增问题的计数）："
                 f"{report['status'].get('BACKLOG', 0) + report['status'].get('READY', 0)}")
    lines.append(f"- 阻塞任务：{len(report['blocked'])}" + (f"（{', '.join(report['blocked'])}）" if report["blocked"] else ""))
    lines.append(f"- 需要审批：{len(report['awaiting'])}" + (f"（{', '.join(report['awaiting'])}）" if report["awaiting"] else ""))
    lines.append("")

    lines += ["## 每周（令八 §10）", ""]
    lines.append(f"- 完成任务（ACCEPTED）：{len(report['accepted'])}"
                 + (f"（{', '.join(report['accepted'])}）" if report["accepted"] else ""))
    lines.append(f"- 证据就绪（VERIFIED，尚未验收）：{len(report['verified'])}")
    lines.append(f"- 实际验收：{len(report['accepted'])} 项由负责人以外的人签署"
                 if report["accepted"] else "- 实际验收：0 项——没有第二个人签署过任何任务")
    lines.append(f"- 新增独立验证：{len(report['independent'])}")
    lines.append(f"- 风险变化：BLOCKED {len(report['blocked'])} 项；REJECTED {report['status'].get('REJECTED', 0)} 项")
    lines.append(f"- 外部采用证据：{UNRECORDED}（没有字段记录采用，星标与下载量不算采用）")
    lines.append(f"- 商业机会：{UNRECORDED}（不可由仓库推导）")
    lines.append("")
    lines.append("### 下周最多五项")
    for i, t in enumerate(report["next"], 1):
        lines.append(f"{i}. `{t['task_id']}` {t['priority']} {t['status']} — {t['task']}")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--since", default=None)
    ap.add_argument("--until", default=None)
    ap.add_argument("--checks", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv[1:])

    until = args.until or dt.date.today().isoformat()
    since = args.since or (dt.date.fromisoformat(until) - dt.timedelta(days=7)).isoformat()

    try:
        doc = load(Path(args.ledger))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read ledger: {exc}", file=sys.stderr)
        return 2

    checks = None
    if args.checks:
        try:
            checks = load(Path(args.checks))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"cannot read checks: {exc}", file=sys.stderr)
            return 2

    report = build(doc.get("tasks", []), git_commits(Path(args.root), since, until),
                   checks, since, until)
    text = render(report)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))