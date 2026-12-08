#!/usr/bin/env python
"""Adoption, measured at the depth the evidence supports -- and no deeper.

Execution order nine, section 9: "每个循环必须通过真实数据验证，不得用下载量或 Star 数代替实际采用." Section 10 lists eleven metrics and demands seven distinct levels between a
registration and an independent verification. Both sentences are about the same
failure: a download count promoted into the word "adoption".

So this tool is mostly a refusal. Given `governance/adoption.json` it checks:

  A1  every metric has a numeric value, a depth from the seven-level ladder, and
      evidence that names where the number came from;
  A2  depth 试用 or above needs an external party AND a receipt or statement from
      that party. Public metrics cannot reach it;
  A3  a metric backed only by downloads/stars may not be deeper than 下载 -- the
      section 9 rule, machine-enforced;
  A4  a depth of NONE means the value is zero, and a positive value cannot have
      depth NONE (both directions, because each direction has its own temptation);
  A5  a loop claimed PRESENT needs a backing metric at 集成 or above;
  A6  each of the seven five-minute items names a file; a missing file is a
      missing item, not a planned one;
  A7  adopters named as a party may not be the maintainer under another spelling.

    python tools/adoption_report.py
    python tools/adoption_report.py --json

Exit codes: 0 no violations; 1 at least one violation; 2 the file cannot be read.

What the report adds beyond the checks: `提供` (the artefact exists) is separated
from `跑通` (somebody ran it this round). Seven of seven five-minute items exist;
three were run. A page that says "seven" would be true and useless.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT = ROOT / "governance" / "adoption.json"

TIERS = ["NONE", "注册", "访问", "下载", "试用", "集成", "生产使用", "独立验证"]
ADOPTING = {"试用", "集成", "生产使用", "独立验证"}
PUBLIC_KINDS = {"public_metric"}
THIRD_PARTY_KINDS = {"receipt", "statement"}
LOOP_STATES = {"NO-SIGNAL", "WEAK", "PRESENT"}


def load(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def check(doc: dict, root: Path = ROOT) -> dict:
    violations: list[dict] = []

    def bad(code: str, target: str, msg: str) -> None:
        violations.append({"code": code, "target": target, "message": msg})

    tiers = doc.get("tiers") or TIERS
    aliases = {a.strip().lower() for a in doc.get("maintainer_aliases", [])}
    metrics = doc.get("metrics", [])
    seen = set()

    for m in metrics:
        mid = m.get("id", "?")
        if mid in seen:
            bad("A1", mid, "指标 id 重复")
        seen.add(mid)

        for key in ("id", "label", "value", "unit", "depth", "evidence", "method"):
            if key not in m:
                bad("A1", mid, f"缺少字段 {key}")
        depth = m.get("depth")
        if depth not in tiers:
            bad("A1", mid, f"depth={depth!r} 不在七级之内")
            continue
        value = m.get("value")
        if not isinstance(value, (int, float)):
            bad("A1", mid, f"value={value!r} 不是数字")
            continue
        evidence = m.get("evidence") or []
        if not evidence:
            bad("A1", mid, "没有说明数字从哪来")

        kinds = {e.get("kind") for e in evidence}
        if kinds and kinds <= PUBLIC_KINDS and tiers.index(depth) > tiers.index("下载"):
            bad("A3", mid, f"只有下载量/Star 作依据，depth 却是 {depth}（令九 §9）")

        if depth in ADOPTING:
            party = (m.get("party") or "").strip()
            if not party:
                bad("A2", mid, f"depth={depth} 但没有外部当事方")
            elif party.lower() in aliases:
                bad("A7", mid, f"外部当事方 {party} 是维护者本人的另一个写法")
            if not (kinds & THIRD_PARTY_KINDS):
                bad("A2", mid, f"depth={depth} 但没有任何来自该方的回执或声明")

        if depth == "NONE" and value != 0:
            bad("A4", mid, f"value={value} 却有 depth=NONE")
        if value != 0 and depth == "NONE":
            bad("A4", mid, f"value={value} 却没有给出深度")
        # A zero count at 注册/访问/下载 is a real measurement ("0 downloads this
        # week"). A zero count at 试用 or deeper is a contradiction: nobody tried
        # it, so nothing was tried.
        if value == 0 and depth in ADOPTING:
            bad("A4", mid, f"value=0 却有 depth={depth}")

    by_id = {m.get("id"): m for m in metrics}
    for loop in doc.get("loops", []):
        lid = loop.get("id", "?")
        state = loop.get("state")
        if state not in LOOP_STATES:
            bad("A5", lid, f"state={state!r} 不在三种之内")
            continue
        if state == "PRESENT":
            backing = loop.get("backing") or []
            deep = [b for b in backing
                    if b in by_id and tiers.index(by_id[b].get("depth", "NONE")) >= tiers.index("集成")]
            if not deep:
                bad("A5", lid, "声称 PRESENT，但没有一条 集成 及以上的指标支撑")

    funnel = doc.get("funnel", [])
    verified = 0
    for item in funnel:
        fid = item.get("id", "?")
        path = item.get("path") or ""
        if not path:
            bad("A6", fid, "没有给出文件位置")
            continue
        if not (root / path).exists():
            bad("A6", fid, f"文件不存在：{path}")
        if item.get("verified"):
            verified += 1

    deep_metrics = [m for m in metrics if m.get("depth") in ADOPTING]
    return {
        "as_of": doc.get("as_of"),
        "metrics": len(metrics),
        "by_depth": {t: sum(1 for m in metrics if m.get("depth") == t) for t in tiers},
        "adopting": [m["id"] for m in deep_metrics],
        "funnel_total": len(funnel),
        "funnel_verified": verified,
        "loops": {l.get("state"): sum(1 for x in doc.get("loops", []) if x.get("state") == l.get("state"))
                  for l in doc.get("loops", [])},
        "reach": doc.get("reach", {}),
        "violations": violations,
    }


def render(r: dict) -> str:
    lines = [f"ADOPTION  as of {r['as_of']}  ({r['metrics']} metrics)"]
    lines.append("")
    lines.append("depth (令九 §10 的七级)  " + "  ".join(
        f"{t}={r['by_depth'][t]}" for t in TIERS if r["by_depth"][t]))
    lines.append("")
    if r["adopting"]:
        lines.append(f"at 试用 or deeper: {len(r['adopting'])}  " + ", ".join(r["adopting"]))
    else:
        lines.append("at 试用 or deeper: 0 of " + str(r["metrics"])
                     + "  -- no metric has a third party behind it")
    lines.append(f"five-minute items:  {r['funnel_total']} present, {r['funnel_verified']} run this round")
    states = ", ".join(f"{k}={v}" for k, v in sorted(r["loops"].items(), key=lambda kv: str(kv[0])))
    lines.append(f"network-effect loops:  {states or 'none recorded'}")
    lines.append("")
    reach = r.get("reach") or {}
    if reach:
        dl = reach.get("pypi_downloads", {})
        gh = reach.get("github", {})
        lines.append("reach (NOT adoption, 令九 §9):")
        lines.append(f"  downloads  24h={dl.get('last_day')}  7d={dl.get('last_week')}  30d={dl.get('last_month')}")
        lines.append(f"  github     stars={gh.get('stars')}  forks={gh.get('forks')}  open issues+PRs={gh.get('open_issues_and_prs')}")
        lines.append("")
    if r["violations"]:
        lines.append(f"VIOLATIONS: {len(r['violations'])}")
        for v in r["violations"]:
            lines.append(f"  {v['code']}  {v['target']}  {v['message']}")
    else:
        lines.append("VIOLATIONS: 0")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--file", default=str(DEFAULT))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv[1:])

    try:
        doc = load(Path(args.file))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read {args.file}: {exc}", file=sys.stderr)
        return 2

    r = check(doc)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(render(r))
    return 1 if r["violations"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))