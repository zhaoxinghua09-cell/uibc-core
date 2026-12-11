"""Five moats, nine value indicators, five stages - and the numbers underneath.

The order says the long-term value must not depend on one product, one founder or
one company, and that no stage may be entered just because time passed. Both
sentences are testable here:

* a moat may not cite an evidence path that does not exist, and may not be
  written without a gap - a moat with no gap is an advertisement;
* the indicators that can be counted are counted from this tree (case
  directories, vectors, failure corpus, git authors, the adoption funnel), and
  the ones that cannot are `UNKNOWN`, never a plausible guess;
* the stage gate reads metrics only. `governance/moats.json` has no date field,
  and any date someone adds later is ignored - a test pins that.

    python tools/moat_report.py            # measure, check, print
    python tools/moat_report.py --write    # also rewrite docs/MOATS-AND-STAGES.md
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(HERE, "governance", "moats.json")
PAGE = os.path.join(HERE, "docs", "MOATS-AND-STAGES.md")

MOAT_LEVELS = ("SOLID", "PARTIAL", "THIN", "ABSENT")
BOTS = ("dependabot", "[bot]", "lgd-bot")


def load(path=DOC):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _count_dirs(path):
    full = os.path.join(HERE, path)
    return sum(1 for n in os.listdir(full) if os.path.isdir(os.path.join(full, n))) \
        if os.path.isdir(full) else 0


def _count_vectors():
    p = os.path.join(HERE, "docs", "conformance", "vectors.json")
    with open(p, encoding="utf-8") as fh:
        return len(json.load(fh)["vectors"])


def _count_files(path):
    total = 0
    for _, _, files in os.walk(os.path.join(HERE, path)):
        total += len(files)
    return total


def _authors():
    try:
        r = subprocess.run(["git", "log", "--format=%ae"], cwd=HERE,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.SubprocessError):
        return []
    return sorted({line.strip().lower() for line in r.stdout.splitlines() if line.strip()})


def _recorded_authors():
    """Fallback for a tree without .git (an sdist, a tarball).

    Without this, the page rendered inside a source distribution would read
    "0 authors" and disagree with the same page in a clone - a freshness test
    failing for a reason that has nothing to do with the change under review.
    The file is written by --write from a real git log, so it is a recording of
    a measurement, not a second source of truth.
    """
    path = os.path.join(HERE, "governance", "authors.json")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    return doc.get("all", []), doc.get("external")


def _adoption():
    """Reuse the adoption funnel rather than restating it a second time."""
    sys.path.insert(0, os.path.join(HERE, "tools"))
    try:
        import adoption_report as ar
        r = ar.check(ar.load(ar.DEFAULT))
        return len(r["adopting"]), r["metrics"]
    except Exception as exc:                      # noqa: BLE001 - report, don't crash
        return "UNKNOWN", f"adoption_report unavailable: {exc}"


def measure(doc):
    aliases = {a.lower() for a in ("Xinghua Zhao", "Zhao Xinghua", "Steven Zhao",
                                   "zhaoxinghua09-cell", "audit-20261208")}
    emails = [e for e in _authors() if not any(b in e for b in BOTS)]
    local = [e for e in emails if e.split("@")[0] in aliases
             or e.split("@")[0].startswith(("zhaoxinghua", "audit-2026"))]
    recorded = None
    if not emails:                                # no .git: use the recorded log
        recorded = _recorded_authors()
    adopting, metrics = _adoption()
    m = {
        "tests_files": len([n for n in os.listdir(os.path.join(HERE, "tests"))
                            if n.startswith("test_") and n.endswith(".py")]),
        "conformance_cases": _count_dirs("conformance/cases"),
        "cases_with_decision": _with_decision(),
        "vectors": _count_vectors(),
        "failure_corpus": _count_files("failure_corpus"),
        "external_authors": len([e for e in emails if e not in local]) if emails else
                           (recorded[1] if recorded else "UNKNOWN"),
        "all_authors": len(emails) if emails else (len(recorded[0]) if recorded else "UNKNOWN"),
        "adoption_at_trial": adopting,
        "adoption_metrics": metrics,
    }
    m["test_assets"] = m["conformance_cases"] + m["vectors"] + m["failure_corpus"]
    # Indicator ids are addressable from the stage predicates, so a stage is
    # blocked by a declared-and-measured number rather than by a second name for
    # the same thing that nobody updates.
    for item in doc["indicators"]:
        m[item["id"]] = indicator_value(item, m)
    return m


def _with_decision():
    cases = os.path.join(HERE, "conformance", "cases")
    dec = os.path.join(HERE, "conformance", "decisions", "cases")
    if not (os.path.isdir(cases) and os.path.isdir(dec)):
        return 0
    have = {n for n in os.listdir(dec) if os.path.isdir(os.path.join(dec, n))}
    return sum(1 for n in os.listdir(cases)
               if os.path.isdir(os.path.join(cases, n)) and n.split("-")[0] in have)


def indicator_value(item, metrics):
    v = item["value"]
    if isinstance(v, str) and v.startswith("computed:"):
        return metrics.get(v.split(":", 1)[1], "UNKNOWN")
    return v


def check(doc, metrics):
    """Everything that can be wrong with the file, as a list of sentences."""
    out = []
    for moat in doc["moats"]:
        mid = moat["id"]
        if moat["level"] not in MOAT_LEVELS:
            out.append(f"{mid}: level {moat['level']!r} not in {MOAT_LEVELS}")
        if not moat.get("gap", "").strip():
            out.append(f"{mid}: no gap written; a moat without a gap is an advertisement")
        if not moat.get("evidence"):
            out.append(f"{mid}: no evidence paths")
        for rel in moat.get("evidence", []):
            if not os.path.exists(os.path.join(HERE, rel)):
                out.append(f"{mid}: evidence path does not exist: {rel}")
    ids = [i["id"] for i in doc["indicators"]]
    if len(ids) != len(set(ids)):
        out.append("duplicate indicator id")
    if len(doc["indicators"]) != 9:
        out.append(f"the order names 9 long-term indicators; this file has "
                   f"{len(doc['indicators'])}")
    for item in doc["indicators"]:
        if indicator_value(item, metrics) == "UNKNOWN" and item["depth"] != "UNKNOWN":
            out.append(f"{item['id']}: value UNKNOWN but depth {item['depth']}; "
                       f"an unknown is not a count")
    for stage in doc["stages"]:
        for name, op, _ in stage["predicates"]:
            if op not in (">=", ">"):
                out.append(f"{stage['id']}: unsupported operator {op!r}")
            if name not in metrics:
                out.append(f"{stage['id']}: metric {name!r} is not measured")
    return out


def _holds(value, op, threshold):
    if not isinstance(value, (int, float)):
        return False
    return value >= threshold if op == ">=" else value > threshold


def stage(doc, metrics):
    """Walk the stages in order and stop at the first unmet predicate.

    Deliberately does not look at any date: `as_of` in the file is a note to
    readers, and a `date` key someone adds to a stage is ignored.
    """
    reached, blocked = "S0", None
    for st in doc["stages"]:
        unmet = [(n, o, t, metrics.get(n)) for n, o, t in st["predicates"]
                 if not _holds(metrics.get(n), o, t)]
        if unmet:
            blocked = (st, unmet)
            break
        reached = st["id"]
    return reached, blocked


def readings(doc, metrics):
    return {
        "moats": {m["level"] for m in doc["moats"]},
        "moat_counts": {lvl: sum(1 for m in doc["moats"] if m["level"] == lvl)
                        for lvl in MOAT_LEVELS},
        "indicators_counted": sum(1 for i in doc["indicators"]
                                  if indicator_value(i, metrics) != "UNKNOWN"),
        "stage": stage(doc, metrics)[0],
    }


def render(doc, metrics, reached, blocked):
    lines = [
        "# 五道护城河、九项价值指标、五个阶段",
        "",
        "> 本页由 `tools/moat_report.py --write` 生成；改内容请改 `governance/moats.json`。",
        "> 阶段不按时间晋级：文件里没有日期字段，加了也不会被读。",
        "",
        f"**当前阶段：{reached}**" + ("" if not blocked else
                                    f"；卡在 {blocked[0]['id']}（{blocked[0]['name']}）"),
        "",
    ]
    if blocked:
        st, unmet = blocked
        lines += ["阻塞项：", ""]
        for name, op, threshold, value in unmet:
            lines.append(f"- `{name} {op} {threshold}`：实测 `{value}`")
        lines.append("")
    lines += ["| 护城河 | 等级 | 已有 | 缺口 |", "|---|---|---|---|"]
    for m in doc["moats"]:
        lines.append(f"| {m['name']} | `{m['level']}` | {m['what_is_there']} | {m['gap']} |")
    lines += ["", "## 九项长期价值指标", "", "| # | 指标 | 值 | 计数方法 | 深度 |", "|---|---|---|---|---|"]
    for i in doc["indicators"]:
        lines.append(f"| {i['id']} | {i['item']} | `{indicator_value(i, metrics)}` | "
                     f"{i['method']} | `{i['depth']}` |")
    lines += ["", "## 实测计数", "", "| 指标 | 值 |", "|---|---|"]
    # `tests_files` is deliberately not rendered: adding a test file would then
    # change the page, so every PR that adds a test would fail the freshness
    # check. It stays on stdout and in the S1 predicate, where the threshold is
    # far from the current value and a new file cannot flip it.
    for key in ("conformance_cases", "cases_with_decision", "vectors",
                "failure_corpus", "test_assets", "all_authors", "external_authors",
                "adoption_at_trial", "adoption_metrics"):
        lines.append(f"| `{key}` | {metrics[key]} |")
    lines += ["", "## 五个阶段", ""]
    for st in doc["stages"]:
        preds = "；".join(f"`{n} {o} {t}`" for n, o, t in st["predicates"])
        lines.append(f"- **{st['id']} {st['name']}** — 进入条件：{preds}")
    return "\n".join(lines).rstrip() + "\n"


def _record_authors(metrics):
    """Keep governance/authors.json in step with a real `git log`."""
    emails = [e for e in _authors() if not any(b in e for b in BOTS)]
    if not emails:
        return
    path = os.path.join(HERE, "governance", "authors.json")
    doc = {
        "_note": ("Recorded from `git log --format=%ae` by `moat_report.py --write`. "
                  "Used only when a tree has no .git (an sdist), so the published "
                  "page reads the same number in a tarball as in a clone."),
        "all": emails,
        "external": metrics["external_authors"],
    }
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def main(argv):
    doc = load()
    metrics = measure(doc)
    found = check(doc, metrics)
    reached, blocked = stage(doc, metrics)
    print("moats:      " + ", ".join(f"{m['id']}={m['level']}" for m in doc["moats"]))
    print(f"indicators: {sum(1 for i in doc['indicators'] if indicator_value(i, metrics) != 'UNKNOWN')} "
          f"of {len(doc['indicators'])} counted, "
          f"{sum(1 for i in doc['indicators'] if indicator_value(i, metrics) == 'UNKNOWN')} unknown")
    print(f"counts:     cases={metrics['conformance_cases']} "
          f"with_decision={metrics['cases_with_decision']} vectors={metrics['vectors']} "
          f"failure_corpus={metrics['failure_corpus']} tests={metrics['tests_files']}")
    print(f"people:     authors={metrics['all_authors']} external={metrics['external_authors']}")
    print(f"adoption:   at trial or deeper {metrics['adoption_at_trial']} of "
          f"{metrics['adoption_metrics']}")
    print(f"stage:      {reached}" + ("" if not blocked else
                                      f"  blocked at {blocked[0]['id']}"))
    if blocked:
        for name, op, threshold, value in blocked[1]:
            print(f"            unmet: {name} {op} {threshold} (measured {value})")
    if found:
        for item in found:
            print("FAIL " + item)
        print(f"\nVERDICT: FAIL ({len(found)} problem(s))")
        return 1
    if "--write" in argv:
        _record_authors(metrics)
        with open(PAGE, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render(doc, metrics, reached, blocked))
        print(f"\nwritten: {os.path.relpath(PAGE, HERE)}")
    print("\nVERDICT: PASS (every moat names a gap, and the stage is read from evidence)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))