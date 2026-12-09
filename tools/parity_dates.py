"""One rule for the four pages that summarise the competitor snapshot.

Each of docs/PARITY-SENSITIVITY.md, docs/D3-BRACKET.md,
docs/COMPETITOR-EVIDENCE-LINES.md and docs/COMPETITOR-REALRUN.md prints an audit
date, copied into its own JSON record. Nothing compared the two, so on
2026-12-09 docs/PARITY-SENSITIVITY.md was backdated to 2026-11-26 by hand and
`parity_sensitivity.py --check` still printed SENSITIVITY OK.

The date is a reading: it says when the numbers were taken. A derived record
therefore carries two dates, and both must be true:

  audited_at            when its own numbers were taken;
  snapshot_audited_at   the date of the snapshot it was read against.

The first is not always the second: docs/competitor-realrun.json was produced by
installing and running the repositories by hand on 2026-11-26, and is still read
against a snapshot refreshed on 2026-12-09. Saying "2026-12-09" on that page
would be a lie about the runs; saying "2026-11-26" alone would hide that its
numbers are read against a newer table. So both dates appear in the record and
on the page.
"""

from __future__ import annotations

import os


def date_fails(name, rec, snap, page_path):
    """Return the failures implied by the two dates, for one derived record."""
    audited = snap.get("audited_at") or ""
    if not audited:
        return ["%s: the snapshot it summarises carries no audited_at" % name]

    fails = []
    read_against = rec.get("snapshot_audited_at")
    if read_against != audited:
        fails.append("%s record was read against a snapshot dated %r, but the snapshot is dated %r "
                     "- its numbers belong to a different table (re-run --run)"
                     % (name, read_against, audited))

    page = open(page_path, encoding="utf-8").read() if os.path.exists(page_path) else ""
    if not page:
        return fails + ["%s page is missing, so the dates it prints cannot be checked" % name]
    if audited not in page:
        fails.append("%s page does not print the snapshot date %s its numbers are read against"
                     % (name, audited))
    taken = rec.get("audited_at") or ""
    if taken and taken != audited and taken not in page:
        fails.append("%s page does not print %s, the day its own numbers (%s) were taken on"
                     % (name, taken, ", ".join(sorted(k for k in rec if k.endswith("_at")))))
    return fails
