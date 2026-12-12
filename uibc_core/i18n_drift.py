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

# Names a translation is expected to carry verbatim. `docs/GLOSSARY.md` already
# says translators keep field names, command names and error codes in their
# original spelling; nothing measured it. A field renamed in Chinese is not a
# stylistic choice, it is two implementations drifting apart, and it is the one
# defect class a heading count cannot see.
SPAN = re.compile(r"`([^`\n]{2,80})`")
_LETTER = re.compile(r"[A-Za-z]")
_NAMEY = re.compile(r"[a-z][A-Z]")            # camelCase


def _looks_like_a_name(tok):
    if not tok or " " in tok or ":" in tok:
        return False
    if not _LETTER.search(tok):
        return False
    return ("_" in tok or "/" in tok or "." in tok or "::" in tok
            or "-" in tok or tok.isupper() or bool(_NAMEY.search(tok)))


def protected_tokens(text):
    """Backticked spans that read as identifiers, in order, deduplicated."""
    seen, out = set(), []
    for m in SPAN.finditer(text):
        tok = m.group(1).strip()
        if tok not in seen and _looks_like_a_name(tok):
            seen.add(tok)
            out.append(tok)
    return out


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


def _kept(tok, page_path, text):
    """A name counts as kept if it appears verbatim, or - for a path that has a
    Chinese companion - if the page points at that companion instead. Naming
    `docs/FAQ.zh-CN.md` where the English says `docs/FAQ.md` is not drift, it is
    the correct link on a Chinese page."""
    if tok in text:
        return True
    if tok == page_path:            # the English page points at this page
        return True
    if tok.endswith(".md") and tok[:-3] + ".zh-CN.md" in text:
        return True
    return False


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
        try:
            src_text = open(os.path.join(root, src), encoding="utf-8").read()
        except OSError:
            src_text = ""
        tokens = protected_tokens(src_text)
        missing = [t for t in tokens if not _kept(t, page["path"], text)]
        out.append({
            "page": page["path"],
            "source": src,
            "nature": page.get("nature"),
            "sections_en": len(en),
            "sections_zh": len(zh),
            "coverage": cov,
            "claimed": claimed,
            "matches": claimed is not None and abs(claimed - cov) <= 1,
            "names_en": len(tokens),
            # Names the English page marks as code that the Chinese page never
            # writes in the same spelling: the reader who types what they read
            # gets a field that does not exist.
            "names_missing": missing,
            # The sections after the last one the Chinese page reaches: a
            # positional reading, so it under-reports (a section moved is not a
            # section missing). It is a floor on what was left out, not a map of
            # what was translated into what.
            "unreached": [t for _, t in en[len(zh):]],
        })
    return out


def render(rows_):
    lines = [
        "# Coverage and name survival of the Chinese pages",
        "",
        "Each row is measured, not declared: the gate counts the `##` and `###`",
        "headings on both sides, checks the number the page itself states, and looks",
        "up every name the English page marks as code.",
        "**Coverage measures structure, not meaning.** A summary that keeps every",
        "heading and drops every sentence reads 100% there. That is why the nature",
        "column stays next to the number, and why a page declared `translation` is",
        "held to 80% of its source's headings while a `summary` is not. The name",
        "column is the second, narrower measurement: it is the only one here that",
        "can catch a field renamed in Chinese.",
        "",
        "| page | nature | source | sections en | sections zh | coverage | stated | names en | names kept | unreached sections |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows_:
        stated = "—" if r["claimed"] is None else "%d%%%s" % (
            r["claimed"], "" if r["matches"] else " ✗")
        kept = r["names_en"] - len(r["names_missing"])
        lines.append("| `%s` | %s | `%s` | %d | %d | %d%% | %s | %d | %d | %d |" % (
            r["page"], r["nature"], r["source"], r["sections_en"],
            r["sections_zh"], r["coverage"], stated, r["names_en"], kept,
            len(r["unreached"])))
    missing = [r["page"] for r in rows_ if r["claimed"] is None]
    wrong = [r["page"] for r in rows_ if r["claimed"] is not None and not r["matches"]]
    lossy = [r for r in rows_ if r["names_missing"]]
    lines += [
        "",
        "## Names that did not survive",
        "",
        "The second number is the one a heading count cannot see. Every backticked",
        "span in the English page that reads as a name — a field, a command, a path,",
        "an error code, a criterion id — is looked up in the Chinese page. A name",
        "that is not there in the same spelling is listed below, because a reader who",
        "types what they read gets a field that does not exist. A page declared a",
        "`translation` is required to lose none; a `summary` is allowed to, and the",
        "losses are published rather than forgiven.",
        "",
    ]
    for r in lossy:
        shown = ", ".join("`%s`" % t for t in r["names_missing"][:12])
        more = "" if len(r["names_missing"]) <= 12 else " …(+%d)" % (
            len(r["names_missing"]) - 12)
        lines.append("- `%s` (%s): %d of %d — %s%s" % (
            r["page"], r["nature"], len(r["names_missing"]), r["names_en"],
            shown, more))
    if not lossy:
        lines.append("- none: every name in every source page survived.")
    lines += [
        "",
        "## What it does not tell you",
        "",
        "- A page can score 100% and be complete in meaning, or score low and still "
        "answer the reader's question. The number bounds one thing only: how much of "
        "the source's **shape** the reader is being handed.",
        "- Nothing here compares a Chinese sentence with an English one. A mistranslated "
        "sentence scores exactly like a correct one. A preserved name says the reader "
        "will not type the wrong field; it says nothing about whether the sentence "
        "around it means what the English means.",
        "- `unreached` is positional: a section that moved is not a section that went "
        "missing, so the count is a floor on the omissions, not a list of them.",
        "- A name counts as kept if it appears verbatim, or — for a path that has a "
        "Chinese companion — if the page points at that companion instead. A file that "
        "was renamed is not a name that drifted.",
        "",
        "Pages stating no number: %d%s. Pages stating a number that does not match the "
        "recomputation: %d%s. Translation pages losing at least one name: %d." % (
            len(missing), (" (" + ", ".join("`%s`" % p for p in missing) + ")")
            if missing else "",
            len(wrong), (" (" + ", ".join("`%s`" % p for p in wrong) + ")")
            if wrong else "",
            sum(1 for r in rows_
                if r["nature"] == "translation" and r["names_missing"])),
        "",
    ]
    return "\n".join(lines)