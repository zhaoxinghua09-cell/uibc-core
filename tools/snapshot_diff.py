"""Two snapshots, one delta: what actually changed between yesterday's reading and today's.

The snapshot file is replaced on every re-measure, so "did any competitor move" was
answerable only by remembering the previous numbers. That is the same failure mode as
comparing two documents by eye. This takes two snapshot files and reports, per object,
whether the head moved, whether the score moved, and whether an object disappeared or
appeared - the last two are the states the registry gate refuses silently.

It does not re-measure, re-score, or rank across dates. A row whose head did not move and
whose score did not move is the only case that can be called "unchanged".
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(p):
    d = json.loads(Path(p).read_text(encoding="utf-8"))
    rows = {r["name"]: r for r in d.get("rows", [])}
    return d, rows


def diff(old_doc, old, new_doc, new):
    only_old = sorted(set(old) - set(new))
    only_new = sorted(set(new) - set(old))
    rows = []
    for name in sorted(set(old) & set(new)):
        o, n = old[name], new[name]
        os_, ns = o.get("score"), n.get("score")
        oh, nh = (o.get("head") or "")[:12], (n.get("head") or "")[:12]
        if oh and nh and oh == nh and os_ == ns:
            state = "unchanged"
        elif oh and nh and oh != nh and os_ == ns:
            state = "moved_head_same_score"
        elif os_ != ns:
            state = "score_changed"
        else:
            state = "status_changed"
        rows.append({"name": name, "state": state, "old_score": os_, "new_score": ns,
                     "old_head": oh, "new_head": nh,
                     "old_status": o.get("status"), "new_status": n.get("status")})
    return {"old_measured_at": old_doc.get("measured_at_utc"), "new_measured_at": new_doc.get("measured_at_utc"),
            "only_in_old": only_old, "only_in_new": only_new, "rows": rows}


def verdict(d):
    """One word a reader can trust: what kind of delta this is."""
    if d["only_in_old"] or d["only_in_new"]:
        return "OBJECT_SET_CHANGED"
    if any(r["state"] == "score_changed" for r in d["rows"]):
        return "SCORED_DIFFERENTLY"
    if all(r["state"] == "unchanged" for r in d["rows"]):
        return "NOTHING_MOVED"
    return "HEADS_MOVED_SCORES_SAME"


def render(d):
    lines = [f"- old: {d['old_measured_at']}", f"- new: {d['new_measured_at']}",
             f"- verdict: **{verdict(d)}**", ""]
    if d["only_in_old"]:
        lines.append(f"- disappeared: {', '.join(d['only_in_old'])}")
    if d["only_in_new"]:
        lines.append(f"- appeared: {', '.join(d['only_in_new'])}")
    lines += ["", "| object | old | new | state |", "|---|---|---|---|"]
    for r in d["rows"]:
        lines.append(f"| {r['name']} | {r['old_score']} @ {r['old_head'] or '-'} | "
                     f"{r['new_score']} @ {r['new_head'] or '-'} | {r['state']} |")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--json", help="write the delta as JSON here")
    ap.add_argument("--md", help="write the delta as Markdown here")
    a = ap.parse_args()
    old_doc, old = load(a.old)
    new_doc, new = load(a.new)
    d = diff(old_doc, old, new_doc, new)
    if a.json:
        Path(a.json).write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    text = render(d)
    if a.md:
        Path(a.md).write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
