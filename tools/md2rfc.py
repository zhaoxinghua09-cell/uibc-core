import io, os, re, sys
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
MD = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "..", "drafts",
                                             "draft-zhao-uibc-evidence-chain-00.md")
src = io.open(MD, encoding="utf-8").read()

REFS_NORM = [("RFC2119", "Key words for use in RFCs to Indicate Requirement Levels", 1997),
             ("RFC8174", "Ambiguity of Uppercase vs Lowercase in RFC 2119 Key Words", 2017)]
REFS_INFO = [("RFC3161", "Internet X.509 Public Key Infrastructure Time-Stamp Protocol (TSP)", 2001)]

# cite these at first mention so the reference list has no dangling entries
for _a, _b in (("AER-1", "[AER1]"), ("BIP-340", "[BIP340]"), ("NIP-01", "[NIP01]")):
    src = src.replace(_a, _b, 1)


"""Markdown -> RFCXML v3 for drafts/*.md. Usage: python md2rfc.py out.xml [in.md]"""


def inline(s):
    s = re.sub(r"\bRFC\s?(\d{3,4})\b", r"@@RFC\1@@", s)
    s = escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`([^`]+)`", r"<tt>\1</tt>", s)
    s = re.sub(r"\[(RFC\d{3,4})\]", r'<xref target="\1"/>', s)
    s = re.sub(r"\[(AER1|BIP340|NIP01)\]", r'<xref target="\1"/>', s)
    s = re.sub(r"@@(RFC\d{3,4})@@", r'<xref target="\1"/>', s)
    return s


lines = src.splitlines()
start = next(i for i, l in enumerate(lines) if l.startswith("## Abstract"))

blocks, i = [], start
while i < len(lines):
    l = lines[i]
    if not l.strip():
        i += 1; continue
    m = re.match(r"^(#{2,4})\s+(.*)$", l)
    if m:
        blocks.append(("h", len(m.group(1)), m.group(2).strip())); i += 1; continue
    if l.strip().startswith("```"):
        i += 1; buf = []
        while i < len(lines) and not lines[i].strip().startswith("```"):
            buf.append(lines[i]); i += 1
        i += 1
        blocks.append(("code", "\n".join(buf))); continue
    if l.lstrip().startswith("|"):
        rows = []
        while i < len(lines) and lines[i].lstrip().startswith("|"):
            r = lines[i].strip()
            if not re.match(r"^\|[\s\|:\-]+\|$", r):
                rows.append([c.strip() for c in r.strip("|").split("|")])
            i += 1
        blocks.append(("table", rows)); continue
    m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", l)
    if m:
        ordered = bool(re.match(r"^\d+\.$", m.group(2)))
        items = []
        while i < len(lines):
            cur = lines[i]
            mm = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", cur)
            if mm:
                items.append(mm.group(3).strip()); i += 1
            elif cur.strip() and (cur.startswith("   ") or cur.startswith("  ")):
                items[-1] += " " + cur.strip(); i += 1
            else:
                break
        blocks.append(("ol" if ordered else "ul", items)); continue
    buf = [l.strip()]
    i += 1
    while i < len(lines) and lines[i].strip() and not re.match(r"^(#{2,4})\s", lines[i]) \
            and not lines[i].lstrip().startswith(("|", "```")) \
            and not re.match(r"^(\s*)([-*]|\d+\.)\s+", lines[i]):
        buf.append(lines[i].strip()); i += 1
    blocks.append(("p", " ".join(buf)))

out = []
depth = 1          # 1 = middle, 2 = section, 3 = subsection
in_back = False
skip_abstract = False   # abstract body is already in <front>


def close_to(target):
    global depth
    while depth > target:
        out.append("</section>"); depth -= 1


for b in blocks:
    kind = b[0]
    if kind == "h":
        title = b[2]
        if in_back:
            globals()["_back_preamble"] = False
        if title.startswith("Abstract"):
            skip_abstract = True
            continue
        skip_abstract = False
        m2 = re.match(r"^(\d+(?:\.\d+)*)\.\s+(.*)$", title)
        if not m2:
            m2 = re.match(r"^(\d+(?:\.\d+)+)\s+(.*)$", title)
        if m2:
            num, name = m2.group(1), m2.group(2).strip()
            if num == "12":
                close_to(1)
                out.append("</middle>\n<back>")
                out.append("<references><name>Normative References</name>")
                for a, tt, y in REFS_NORM:
                    out.append(f'<reference anchor="{a}" target="https://www.rfc-editor.org/rfc/{a.lower()}">'
                               f'<front><title>{escape(tt)}</title><author><organization/></author>'
                               f'<date year="{y}"/></front><seriesInfo name="RFC" value="{a[3:]}"/></reference>')
                out.append("</references>")
                out.append("<references><name>Informative References</name>")
                for a, tt, y in REFS_INFO:
                    out.append(f'<reference anchor="{a}" target="https://www.rfc-editor.org/rfc/{a.lower()}">'
                               f'<front><title>{escape(tt)}</title><author><organization/></author>'
                               f'<date year="{y}"/></front><seriesInfo name="RFC" value="{a[3:]}"/></reference>')
                out.append('<reference anchor="AER1"><front><title>Agent Execution Receipts (AER-1)</title>'
                           '<author><organization/></author><date/></front>'
                           '<seriesInfo name="Internet-Draft" value="draft-zambo-aer1-26"/></reference>')
                out.append('<reference anchor="BIP340"><front><title>Schnorr Signatures for secp256k1</title>'
                           '<author><organization/></author><date year="2020"/></front></reference>')
                out.append('<reference anchor="NIP01"><front><title>Nostr Event Serialization (NIP-01)</title>'
                           '<author><organization/></author><date/></front></reference>')
                out.append("</references>")
                in_back = True
                depth = 1
                continue
            level = 2 + num.count(".")
            close_to(level - 1)
            anchor = f' anchor="s{num}"' if level == 2 else ""
            out.append(f'<section{anchor}><name>{escape(name)}</name>')
            depth = level
        else:  # appendix: unnumbered, top level in back
            close_to(1)
            out.append(f'<section numbered="false"><name>{escape(title)}</name>')
            depth = 2
        continue
    if skip_abstract:
        continue
    if in_back and globals().get("_back_preamble", True) and kind != "h":
        continue
    if kind == "h":
        globals()["_back_preamble"] = False
    if kind == "p":
        out.append(f"<t>{inline(b[1])}</t>")
    elif kind == "code":
        out.append(f'<sourcecode type="text">{escape(b[1])}</sourcecode>')
    elif kind in ("ul", "ol"):
        out.append(f"<{kind}>")
        for it in b[1]:
            out.append(f"<li><t>{inline(it)}</t></li>")
        out.append(f"</{kind}>")
    elif kind == "table":
        rows = b[1]
        tbl = globals().get("_tbl", 0) + 1; globals()["_tbl"] = tbl
        out.append(f"<table><name>Table {tbl}</name>")
        out.append("<thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in rows[0]) + "</tr></thead>")
        out.append("<tbody>")
        for r in rows[1:]:
            out.append("<tr>" + "".join(f"<td>{inline(r[k] if k < len(r) else '')}</td>"
                                          for k in range(max(len(r), 1))) + "</tr>")
        out.append("</tbody></table>")

close_to(1)
if not in_back:
    out.append("</middle>")

body = "\n".join(out)
xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<rfc xmlns:xi="http://www.w3.org/2001/XInclude" version="3" ipr="trust200902"
     docName="draft-zhao-uibc-evidence-chain-00" category="info" submissionType="IETF" xml:lang="en">
  <front>
    <title abbrev="UIBC">Agent Lifecycle Evidence Chain (UIBC): Package Structure, Verification, and External Anchoring</title>
    <seriesInfo name="Internet-Draft" value="draft-zhao-uibc-evidence-chain-00"/>
    <author fullname="X. Zhao"><address><postal><country/></postal></address></author>
    <date year="2026" month="December" day="7"/>
    <area>Security</area>
    <abstract><t>An autonomous agent leaves a trail of actions, but that trail is normally produced, stored and verified by the same party it is supposed to convince. This document specifies a portable package that binds an agent's identity, lifecycle, and action evidence into one hash-committed structure, gives a nineteen-check verification procedure with three-valued outcomes, and specifies how to commit the resulting root to backends the operator cannot rewrite.</t></abstract>
  </front>
  <middle>
{body}
  </back>
</rfc>
'''

open(sys.argv[1], "w", encoding="utf-8").write(xml)
print("WROTE", sys.argv[1], len(xml), "bytes")
