"""Real runs: we installed two of the audited repositories and ran *their own*
test suites, and recorded what came back.

Why this is separate from the parity table: the table measures "does the
repository carry mutation evidence an outsider can re-run". A green test suite
says the repository's build is healthy - it says nothing about bit-level or
address-level mutation. So a real run may never move a score, and this tool
fails if a record claims otherwise.

    python tools/parity_realrun.py --run     # (not implemented here: runs were
                                             #  performed by hand, see the record)
    python tools/parity_realrun.py --check   # offline: record is internally
                                             #  consistent and consistent with
                                             #  the pinned snapshot

The record is `docs/competitor-realrun.json`; the page is generated from it, so
there is exactly one place a number can be typed.
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPSHOT = os.path.join(HERE, "docs", "competitor-parity.json")
RECORD = os.path.join(HERE, "docs", "competitor-realrun.json")
PAGE = os.path.join(HERE, "docs", "COMPETITOR-REALRUN.md")


def _lock_cell(lock):
    if not lock:
        return "**无锁文件**"
    return "`%s` `%s`" % (lock["name"], lock["sha256"][:8])


def load():
    rec = json.load(open(RECORD, encoding="utf-8"))
    snap = json.load(open(SNAPSHOT, encoding="utf-8"))
    return rec, snap


def render(rec):
    lines = [
        "# 真装真跑：两家竞品的测试套件跑出了什么（每次重写本页）",
        "",
        "真跑于 %s；本页对照的竞品快照为 %s，下表 7 家的固定 commit 与该快照一致，"
        "所以那天的跑数仍对得上今天的表。主机 %s。"
        % (rec["audited_at"], rec.get("snapshot_audited_at") or "（未记录）", rec["host"]),
        "",
        "**这不是加分项，也不是减分项。** %s" % rec["what_this_is"],
        "",
        "| 仓库 | 固定 commit | 依赖锁 | 用例 | 过 | 红 | 跳过 | 耗时 s | 退出码 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rec["records"]:
        lock = r.get("lockfile")
        lines.append("| `%s` | `%s` | %s | %d | %d | %d | %d | %.2f | %d |" % (
            r["repo"], r["sha"][:12], _lock_cell(lock), r["tests"], r["passed"], r["failed"],
            r["skipped"], r["seconds"], r["exit_code"]))
    pinned = sum(1 for r in rec["records"] if r.get("lockfile"))
    unpinned = [r["repo"] for r in rec["records"] if not r.get("lockfile")]
    lines += ["",
              "**依赖能不能钉死，逐家说清：%d 家的安装被锁文件钉住在那个 commit 上（谁能解开同一个 tarball，就能拿到同一组依赖）；"
              "%d 家没有锁文件（%s），它们的依赖由 semver 区间解析，今天重装可能拿到跟 11-26 不同的版本 —— 那天的绿不能保证重跑也绿。**"
              % (pinned, len(unpinned), "、".join("`%s`" % u for u in unpinned) or "无")]
    for r in rec["records"]:
        lock = r.get("lockfile")
        lines += ["", "## `%s`" % r["repo"], "",
                  "- 依赖锁：%s" % ("`%s` sha256 `%s`（%d 字节），取自同一个 pin" % (
                      lock["name"], lock["sha256"], lock["bytes"]) if lock else
                      "该 commit 上没有锁文件 —— 这条记录的依赖集**没有被钉死**，读它的时候要把这一点算进去"),
                  "- 安装：%s" % r["install"],
                  "- 套件：`%s` → %d 文件 / %d 用例 / %d 红 / %d 跳过 / %.2f s / exit %d" % (
                      r["suite"], r["files"], r["tests"], r["failed"], r["skipped"],
                      r["seconds"], r["exit_code"])]
        if r.get("as_written_failed"):
            lines.append("- 按原样跑不动的部分：%s" % r["as_written_failed"])
        for f in r.get("failures", []):
            lines.append("- 红的那条：`%s` —— %s 读法：%s" % (f["test"], f["kind"], f["read_as"]))
        if r.get("extra_probe"):
            p = r["extra_probe"]
            lines.append("- 额外探针：%s → exit %d。%s 读法：%s" % (
                p["name"], p["exit_code"], p["cause"], p["read_as"]))
        lines.append("- 结论：%s" % r["verdict"])
    lines += ["", "## 为什么这些数字不进表", "",
              "%s" % rec["score_impact"]["why"],
              "", "改分条数：**%d**。" % rec["score_impact"]["changed_scores"], "",
              "复跑：`python tools/parity_realrun.py --check`（离线比对记录与快照）。真跑本身是可复现的人工步骤，"
              "命令与踩到的坑都写在记录里，不假装是一条命令能复现的流水线。", ""]
    return "\n".join(lines)


_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))  # run as a script or imported
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)
from parity_dates import date_fails  # noqa: E402


def check(rec=None, snap=None, page_text=None):
    if rec is None or snap is None:
        rec, snap = load()
    fails = []
    fails += date_fails('realrun', rec, snap, PAGE)
    by_repo = {r["repo"]: r for r in snap["repos"] if "error" not in r}
    if not rec["records"]:
        fails.append("the record holds no real runs")
    for r in rec["records"]:
        s = by_repo.get(r["repo"])
        if not s:
            fails.append("%s is not in the pinned snapshot" % r["repo"])
            continue
        if s["sha"] != r["sha"]:
            fails.append("%s runs at %s but the table pins %s" % (r["repo"], r["sha"][:12], s["sha"][:12]))
        if r["passed"] + r["failed"] + r["skipped"] != r["tests"]:
            fails.append("%s counts do not add up (%d+%d+%d != %d)" % (
                r["repo"], r["passed"], r["failed"], r["skipped"], r["tests"]))
        if (r["exit_code"] == 0) != (r["failed"] == 0):
            fails.append("%s exit code disagrees with its failure count" % r["repo"])
        if r.get("affects_score"):
            fails.append("%s claims to affect the score - a real run never does" % r["repo"])
        pin = s.get("lockfile")
        if "lockfile" not in r:
            fails.append("%s does not say which dependencies it installed against "
                         "(lockfile field is what an outsider needs to reproduce it)" % r["repo"])
        elif r["lockfile"] != pin:
            got = (r["lockfile"] or {}).get("sha256", "none")
            want = (pin or {}).get("sha256", "none")
            fails.append("%s records dependencies %s… but the tarball at that commit resolves them %s…"
                         % (r["repo"], got[:8], want[:8]))
        if not r.get("verdict"):
            fails.append("%s has no verdict, so a reader cannot tell what the number means" % r["repo"])
    if rec["score_impact"]["changed_scores"] != 0:
        fails.append("score_impact says %d scores changed" % rec["score_impact"]["changed_scores"])
    if page_text is None:
        page_text = open(PAGE, encoding="utf-8").read() if os.path.exists(PAGE) else ""
    page = page_text
    if "不改" not in page and "不是加分项" not in page:
        fails.append("page does not say the real runs leave the table alone")
    for r in rec["records"]:
        if "`%s`" % r["repo"] not in page:
            fails.append("page does not list %s" % r["repo"])
        lock = r.get("lockfile")
        if lock:
            if lock["sha256"][:8] not in page:
                fails.append("page does not print the dependency lock %s… for %s, "
                             "so a reader cannot tell which dependency state was measured"
                             % (lock["sha256"][:8], r["repo"]))
        elif "无锁文件" not in page:
            fails.append("page does not say %s has no lockfile, so the run reads as reproducible "
                         "when it is not" % r["repo"])
    if fails:
        for f in fails[:6]:
            print("FAIL", f)
        print("\nREALRUN FAIL (%d problem(s))" % len(fails))
        return 1
    tot = sum(r["tests"] for r in rec["records"])
    red = sum(r["failed"] for r in rec["records"])
    print("REALRUN OK: %d repositories installed and run for real, %d tests, %d red, 0 score change"
          % (len(rec["records"]), tot, red))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true", help="runs are performed by hand; see the record")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--write-page", action="store_true")
    ap.add_argument("--stamp-deps", action="store_true",
                    help="copy each run's dependency lock from the pinned snapshot, refusing on a pin mismatch")
    args = ap.parse_args()
    if args.write_page:
        rec, _ = load()
        with open(PAGE, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render(rec))
        print("written", PAGE)
        return 0
    if args.stamp_deps:
        rec, snap = load()
        by_repo = {r["repo"]: r for r in snap["repos"] if "error" not in r}
        rc = 0
        for r in rec["records"]:
            s = by_repo.get(r["repo"])
            if not s or s["sha"] != r["sha"]:
                print("REFUSE %s: it is not pinned to a surveyed commit" % r["repo"])
                rc = 1
                continue
            r["lockfile"] = s.get("lockfile")
            print("%-45s %s" % (r["repo"], (r["lockfile"] or {}).get("sha256", "none")[:12]))
        if rc == 0:
            with open(RECORD, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(rec, fh, ensure_ascii=False, indent=2)
                fh.write("\n")
            print("written", RECORD)
        return rc
    if args.run:
        print("real runs are manual (npm/pnpm install + their own test script); "
              "record what came back in docs/competitor-realrun.json")
        return 0
    return check()


if __name__ == "__main__":
    sys.exit(main())
