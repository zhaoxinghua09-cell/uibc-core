#!/usr/bin/env python
"""The task ledger has rules; this is the only place they are enforced.

Execution order eight asks for a single control system in which every task has an
id, an owner, a reviewer, an acceptance condition, an evidence location and a
status -- and in which unfinished work cannot be presented as finished. Written
down, those are adjectives. As a validator they are decidable, and that is the
difference this tool makes:

* an id that does not match its module, two tasks sharing an id, a status or
  priority outside the eight and four the order names -- L1 to L4;
* a dependency on a task that does not exist, on itself, or on a cycle -- L5;
* a task called VERIFIED while something it depends on is still IN_PROGRESS --
  L6, which is the "later module silently covers an earlier failure" pattern the
  order forbids in section 7, moved from prose into a graph walk;
* evidence that is required, declared, and then does not exist on disk -- L7.
  A `pending:` path is allowed only below VERIFIED, so the ledger can plan
  evidence without claiming it;
* ACCEPTED with the owner as reviewer, without an approval record, or without
  the eight fields of section 11 -- L8/L9. VERIFIED is not ACCEPTED: one means
  the evidence is there, the other means somebody other than the author said so.

    python tools/ledger_check.py
    python tools/ledger_check.py --gate      # release gate: any open P0 fails
    python tools/ledger_check.py --json

Exit codes: 0 clean; 1 violations (or, with --gate, an open P0 or a requested
approval); 2 the ledger cannot be read.

Why a gate at all: section 4 says an unresolved P0 may not be covered by adding
features. A count nobody consults does not enforce that. `--gate` is meant to be
run before a release claim, and it is expected to fail today -- nine P0 tasks are
open, and that number is the honest state of the project, not a bug in the tool.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LEDGER = ROOT / "governance" / "tasks.json"

STATUSES = ["BACKLOG", "READY", "IN_PROGRESS", "BLOCKED", "IN_REVIEW", "VERIFIED", "ACCEPTED", "REJECTED"]
PRIORITIES = ["P0", "P1", "P2", "P3"]
# Section 3: statuses in this order; a task may only depend on one at or after
# itself in the pipeline. REJECTED is terminal and satisfies nothing.
PIPELINE = ["BACKLOG", "READY", "IN_PROGRESS", "IN_REVIEW", "VERIFIED", "ACCEPTED"]
SATISFIED = {"VERIFIED", "ACCEPTED", "REJECTED"}
NEEDS_EVIDENCE = {"IN_PROGRESS", "IN_REVIEW", "VERIFIED", "ACCEPTED"}
NEEDS_RESOLVED = {"VERIFIED", "ACCEPTED"}
ID_RE = re.compile(r"^[A-Z]{3,5}-\d{3}$")
SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")

REQUIRED = ["task_id", "module", "task", "priority", "owner", "reviewer", "dependency",
            "baseline_sha", "acceptance", "evidence", "status", "approval", "risk"]
OPTIONAL = ["verified_at", "note"]

# Section 11 A-H, mapped onto ledger fields. A is `task`, B is `baseline_sha`,
# C is the run record named in evidence, D is the input/output pair, E is
# `evidence`, F is `acceptance`, G is `reviewer`, H is `risk`.
SECTION11 = ["task", "baseline_sha", "acceptance", "evidence", "reviewer", "risk"]

UNASSIGNED = {"", "UNASSIGNED", "unassigned", "TBD", "none"}


def load(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def git_has_commit(sha: str) -> bool:
    out = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{sha}^{{commit}}"],
                         capture_output=True)
    return out.returncode == 0


def evidence_kind(entry: str) -> str:
    """local / external / pending. Only `local` can be checked here."""
    low = entry.strip()
    if low.startswith("external:"):
        return "external"
    if low.startswith("pending:"):
        return "pending"
    return "local"


def check(doc: dict, root: Path = ROOT, sha_exists=None) -> dict:
    """Return violations plus counts. Pure except for the injected sha_exists."""
    sha_exists = sha_exists or git_has_commit
    tasks = doc.get("tasks", [])
    modules = doc.get("modules", {})
    violations: list[dict] = []

    def bad(code: str, task_id: str, msg: str) -> None:
        violations.append({"code": code, "task_id": task_id, "message": msg})

    by_id: dict[str, dict] = {}

    # L1 schema, L2 ids, L3 uniqueness, L4 enums
    for i, t in enumerate(tasks):
        tid = str(t.get("task_id", f"#{i}"))
        missing = [k for k in REQUIRED if k not in t]
        extra = [k for k in t if k not in REQUIRED and k not in OPTIONAL]
        if missing:
            bad("L1", tid, "缺少字段：" + ", ".join(missing))
        if extra:
            bad("L1", tid, "未知字段（拼写错误不会被静默忽略）：" + ", ".join(extra))

        if not ID_RE.match(tid):
            bad("L2", tid, "编号不符合 <前缀>-<三位数字>")
        else:
            prefix = tid.split("-")[0]
            if prefix not in modules:
                bad("L2", tid, f"编号前缀 {prefix} 不在模块表里")
            elif t.get("module") != prefix:
                bad("L2", tid, f"module={t.get('module')} 与编号前缀 {prefix} 不一致")

        if tid in by_id:
            bad("L3", tid, "编号重复")
        else:
            by_id[tid] = t

        if t.get("status") not in STATUSES:
            bad("L4", tid, f"status={t.get('status')!r} 不在八个状态内")
        if t.get("priority") not in PRIORITIES:
            bad("L4", tid, f"priority={t.get('priority')!r} 不在四级内")

    # L5 dependencies exist, no self-reference, no cycle
    for tid, t in by_id.items():
        for dep in t.get("dependency") or []:
            if dep == tid:
                bad("L5", tid, "依赖自己")
            elif dep not in by_id:
                bad("L5", tid, f"依赖不存在的任务 {dep}")

    state: dict[str, int] = {}

    def walk(tid: str, stack: list[str]) -> None:
        if state.get(tid) == 2:
            return
        if state.get(tid) == 1:
            bad("L5", tid, "依赖成环：" + " → ".join(stack + [tid]))
            return
        state[tid] = 1
        for dep in by_id.get(tid, {}).get("dependency") or []:
            if dep in by_id:
                walk(dep, stack + [tid])
        state[tid] = 2

    for tid in by_id:
        walk(tid, [])

    # L6 a task may not be ahead of what it depends on
    for tid, t in by_id.items():
        st = t.get("status")
        if st not in NEEDS_RESOLVED and st != "IN_REVIEW":
            continue
        for dep in t.get("dependency") or []:
            d = by_id.get(dep)
            if d and d.get("status") not in SATISFIED:
                bad("L6", tid, f"{st} 依赖的 {dep} 仍是 {d.get('status')}")

    # L7 evidence
    stats = {"local": 0, "external": 0, "pending": 0, "missing": 0}
    for tid, t in by_id.items():
        st = t.get("status")
        entries = t.get("evidence") or []
        if st in NEEDS_EVIDENCE and not entries:
            bad("L7", tid, f"{st} 必须给出证据位置")
        local_ok = 0
        for entry in entries:
            kind = evidence_kind(entry)
            stats[kind] += 1
            if kind == "local":
                if (root / entry).exists():
                    local_ok += 1
                else:
                    stats["missing"] += 1
                    bad("L7", tid, f"证据位置不存在：{entry}")
            elif kind == "pending" and st in NEEDS_RESOLVED:
                bad("L7", tid, f"{st} 不能引用尚未存在的证据：{entry}")
        if st in NEEDS_RESOLVED and entries and local_ok == 0 and not any(
                evidence_kind(e) == "local" for e in entries):
            bad("L9", tid, f"{st} 但没有任何可在本树核对的证据（只引用了 external/pending）")

    # L8 ACCEPTED needs a second person, an approval record and section 11
    for tid, t in by_id.items():
        if t.get("status") != "ACCEPTED":
            continue
        if str(t.get("reviewer", "")).strip() in UNASSIGNED:
            bad("L8", tid, "ACCEPTED 但没有复核人")
        elif t.get("reviewer") == t.get("owner"):
            bad("L8", tid, "ACCEPTED 的复核人与负责人同一人")
        ap = t.get("approval") or {}
        if ap.get("state") != "approved":
            bad("L8", tid, f"ACCEPTED 的审批状态是 {ap.get('state')!r}")
        for k in ("by", "at", "how"):
            if not str(ap.get(k) or "").strip():
                bad("L8", tid, f"审批记录缺 {k}")
        for k in SECTION11:
            if not t.get(k):
                bad("L8", tid, f"第 11 节字段 {k} 为空")
        if not str(t.get("verified_at") or "").strip():
            bad("L8", tid, "ACCEPTED 缺 verified_at（何时验的）")

    # L10 baseline is a real commit, or declared unresolvable
    for tid, t in by_id.items():
        sha = str(t.get("baseline_sha") or "")
        if not sha:
            bad("L10", tid, "baseline_sha 为空")
        elif SHA_RE.match(sha):
            if not sha_exists(sha):
                bad("L10", tid, f"baseline_sha {sha} 不在本仓历史里")
        elif not (sha.startswith("external:") or sha.startswith("pending:")):
            bad("L10", tid, f"baseline_sha 既不是提交也不是 external:/pending: 声明：{sha}")

    counts = {s: 0 for s in STATUSES}
    pcounts = {p: 0 for p in PRIORITIES}
    for t in by_id.values():
        if t.get("status") in counts:
            counts[t["status"]] += 1
        if t.get("priority") in pcounts:
            pcounts[t["priority"]] += 1

    open_p0 = [tid for tid, t in sorted(by_id.items())
               if t.get("priority") == "P0" and t.get("status") != "ACCEPTED"]
    awaiting = [tid for tid, t in sorted(by_id.items())
                if (t.get("approval") or {}).get("state") == "requested"]
    unassigned = [tid for tid, t in sorted(by_id.items())
                  if str(t.get("reviewer", "")).strip() in UNASSIGNED]
    empty_modules = sorted(m for m in modules if not any(t.get("module") == m for t in by_id.values()))

    return {
        "tasks": len(by_id),
        "modules": len(modules),
        "status": counts,
        "priority": pcounts,
        "open_p0": open_p0,
        "awaiting_approval": awaiting,
        "unassigned_reviewer": unassigned,
        "empty_modules": empty_modules,
        "evidence": stats,
        "violations": violations,
    }


def render(report: dict) -> str:
    lines = []
    lines.append(f"LEDGER  {report['tasks']} tasks across {report['modules']} modules")
    lines.append("")
    lines.append("status     " + "  ".join(f"{s}={report['status'][s]}" for s in STATUSES))
    lines.append("priority   " + "  ".join(f"{p}={report['priority'][p]}" for p in PRIORITIES))
    lines.append("")
    ev = report["evidence"]
    lines.append(f"evidence   local={ev['local']} external={ev['external']} pending={ev['pending']}"
                 f" missing={ev['missing']}")
    lines.append(f"open P0    {len(report['open_p0'])}" + ("  " + ", ".join(report["open_p0"])
                                                          if report["open_p0"] else ""))
    if report["awaiting_approval"]:
        lines.append("awaiting approval  " + ", ".join(report["awaiting_approval"]))
    if report["unassigned_reviewer"]:
        lines.append(f"no reviewer        {len(report['unassigned_reviewer'])} of {report['tasks']}")
    if report["empty_modules"]:
        lines.append("modules with no task  " + ", ".join(report["empty_modules"]))
    lines.append("")
    if report["violations"]:
        lines.append(f"VIOLATIONS: {len(report['violations'])}")
        for v in report["violations"]:
            lines.append(f"  {v['code']}  {v['task_id']}  {v['message']}")
    else:
        lines.append("VIOLATIONS: 0")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--gate", action="store_true",
                    help="release gate: an open P0 or a requested approval fails")
    args = ap.parse_args(argv[1:])

    try:
        doc = load(Path(args.ledger))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read ledger: {exc}", file=sys.stderr)
        return 2

    report = check(doc)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render(report))

    if report["violations"]:
        return 1
    if args.gate and (report["open_p0"] or report["awaiting_approval"]):
        print()
        print("GATE: not releasable -- " + str(len(report["open_p0"])) + " open P0, "
              + str(len(report["awaiting_approval"])) + " approval(s) requested.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))