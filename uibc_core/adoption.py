"""The eight operating numbers of order 20, read from the adoption ledger.

`governance/adoption.json` already carries the eleven adoption metrics from
order nine. Order 20 section 6 asks for eight numbers about use rather than
reach, and three of them (first success, upgrade success, retention) were not
in that ledger at all. This module maps the eight onto the existing rows and
says what each one is allowed to claim, so the answer is computed from one
ledger instead of being typed into a second one.

The rules are the same as the ledger's: a zero has been looked for and not
found, `UNKNOWN` means nobody could look, and downloads or stars never stand in
for a user.
"""
from __future__ import annotations

MEASURED = "MEASURED"
ZERO = "ZERO"
UNKNOWN = "UNKNOWN"

# order-20 name -> adoption ledger row
MAPPING = {
    "external_deployments": "ADOPT-10",
    "third_party_implementations": "ADOPT-03",
    "independent_test_runs": "ADOPT-06",
    "external_issues_fixed": "ADOPT-08",
    "first_success_seconds": "ADOPT-12",
    "upgrade_success_rate": "ADOPT-13",
    "real_integrations": "ADOPT-05",
    "retained_users": "ADOPT-14",
}

DECIDING = ("external_deployments", "third_party_implementations", "independent_test_runs")


def _status(row):
    value = row.get("value")
    if value is None:
        return UNKNOWN
    if value == 0:
        return ZERO
    return MEASURED


def metrics_from_ledger(doc):
    """Turn the ledger rows into the eight order-20 numbers."""
    rows = {m["id"]: m for m in doc.get("metrics", [])}
    out = []
    for name, ident in MAPPING.items():
        row = rows.get(ident)
        if row is None:
            out.append({"metric": name, "status": UNKNOWN, "value": None,
                        "source": "", "row": ident,
                        "note": "the ledger has no row %s" % ident})
            continue
        evidence = (row.get("evidence") or [{}])[0]
        out.append({
            "metric": name,
            "status": _status(row),
            "value": row.get("value"),
            "source": evidence.get("ref", ""),
            "row": ident,
            "label": row.get("label", ""),
            "party": row.get("party", ""),
            "note": evidence.get("note", ""),
        })
    return out


def verdict(metrics):
    """`established` needs a deployment, an implementation and an outside run."""
    by = {m["metric"]: m for m in metrics}
    reasons = []
    for name in DECIDING:
        m = by.get(name)
        if m is None:
            reasons.append("%s is not in the ledger" % name)
        elif m["status"] != MEASURED or not (m.get("value") or 0) > 0:
            reasons.append("%s is %s" % (name, m["status"]))
    if not any(m["metric"] == "independent_test_runs" and (m.get("party") or "") not in ("", "maintainer")
               for m in metrics):
        reasons.append("no independent run by a non-maintainer")
    return {
        "established": not reasons,
        "reasons": reasons,
        "unknown": [m["metric"] for m in metrics if m["status"] == UNKNOWN],
    }


def summarise(metrics):
    v = verdict(metrics)
    by = {m["metric"]: m for m in metrics}
    return ("ADOPTION %s: deployments=%s implementations=%s independent_runs=%s "
            "integrations=%s unknown=%d" % (
                "ESTABLISHED" if v["established"] else "NOT_MET",
                _word(by["external_deployments"]),
                _word(by["third_party_implementations"]),
                _word(by["independent_test_runs"]),
                _word(by["real_integrations"]),
                len(v["unknown"])))


def _word(m):
    return m["status"] if m["status"] != MEASURED else m["value"]