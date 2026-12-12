"""Measure, per page, how much of its English source actually reached it.

Replaces a declaration with a number that can be wrong: each non-authoritative
page states its structural coverage, and the gate recomputes it. What is
measured is structure (how many of the source's sections appear), not meaning -
a summary that keeps every heading and drops every sentence would still read as
100% here, which is why the number is published next to the nature of the page
rather than instead of it.
"""

import json
import os
import re

COVERAGE = re.compile(r"(?:coverage|覆盖)\s*[:：]\s*(\d{1,3})\s*%", re.I)


def _headings(path):
    out = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                m = re.match(r"^(#{2,3})\s+(.*\S)\s*$", line)
                if m:
                    out.append((len(m.group(1)), m.group(2)))
    except OSError:
        return []
    return out


def rows(root):
    data = json.load(open(os.path.join(root, "governance", "i18n", "pages.json"),
                          encoding="utf-8"))
    out = []
    for page in data.get("pages", []):
        if page.get("lang") == "en" or not page.get("source"):
            continue
        src = page["source"]
        en = _headings(os.path.join(root, src))
        zh = _headings(os.path.join(root, page["path"]))
        cov = 100 if not en else min(100, round(100 * len(zh) / len(en)))
        text = ""
        try:
            text = open(os.path.join(root, page["path"]), encoding="utf-8").read()
        except OSError:
            pass
        m = COVERAGE.search(text)
        claimed = int(m.group(1)) if m else None
        out.append({
            "page": page["path"],
            "source": src,
            "nature": page.get("nature"),
            "sections_en": len(en),
            "sections_zh": len(zh),
            "coverage": cov,
            "claimed": claimed,
            "matches": claimed is not None and abs(claimed - cov) <= 1,
            # The sections after the last one the Chinese page reaches: a
            # positional reading, so it under-reports (a section moved is not a
            # section missing). It is a floor on what was left out, not a map of
            # what was translated into what.
            "unreached": [t for _, t in en[len(zh):]],
        })
    return out


def render(rows_):
    lines = [
        "# Structural coverage of the Chinese pages",
        "",
        "Each row is measured, not declared: the gate counts the `##` and `###`",
        "headings on both sides and checks the number the page itself states.",
        "**What this measures is structure, not meaning.** A summary that keeps every",
        "heading and drops every sentence reads 100% here. That is why the nature",
        "column stays next to the number, and why a page declared `translation` is",
        "held to 80% of its source's headings while a `summary` is not.",
        "",
        "| page | nature | source | sections en | sections zh | coverage | stated | unreached sections |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows_:
        stated = "—" if r["claimed"] is None else "%d%%%s" % (
            r["claimed"], "" if r["matches"] else " ✗")
        lines.append("| `%s` | %s | `%s` | %d | %d | %d%% | %s | %d |" % (
            r["page"], r["nature"], r["source"], r["sections_en"],
            r["sections_zh"], r["coverage"], stated, len(r["unreached"])))
    missing = [r["page"] for r in rows_ if r["claimed"] is None]
    wrong = [r["page"] for r in rows_ if r["claimed"] is not None and not r["matches"]]
    lines += [
        "",
        "## What it does not tell you",
        "",
        "- A page can score 100% and be complete in meaning, or score low and still "
        "answer the reader's question. The number bounds one thing only: how much of "
        "the source's **shape** the reader is being handed.",
        "- Nothing here compares a Chinese sentence with an English one. A mistranslated "
        "sentence scores exactly like a correct one.",
        "- `unreached` is positional: a section that moved is not a section that went "
        "missing, so the count is a floor on the omissions, not a list of them.",
        "",
        "Pages stating no number: %d%s. Pages stating a number that does not match the "
        "recomputation: %d%s." % (
            len(missing), (" (" + ", ".join("`%s`" % p for p in missing) + ")")
            if missing else "",
            len(wrong), (" (" + ", ".join("`%s`" % p for p in wrong) + ")")
            if wrong else ""),
        "",
    ]
    return "\n".join(lines)