"""Parity against the real corpus, not against a toy rule.

The previous change built a harness that judges a *foreign runner's mechanics* on
a three-valued rule small enough to implement twice by hand. That was honest and
useless for the corpus: it never asks whether an outside implementation reaches
the same verdicts on the real cases.

This module makes that askable, and is careful about what the answer means:

* the expected answers come from **this repository's own runner** over the
  committed corpus, frozen into a table. So the table is a *parity target*, not
  a truth claim. If our runner is wrong, the table is wrong the same way, and
  the table says so in its own header rather than implying agreement with the
  specification.
* the table is bound to the corpus by the sha256 of `conformance/MANIFEST.sha256`,
  and to itself by a digest over its rows. Editing a row by hand breaks the
  digest; changing the corpus breaks the binding. Either way the comparison
  refuses instead of silently measuring against something else.
* divergence is reported per case with the reason-code sets on both sides, so a
  disagreement names what differs instead of scoring a percentage.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["Case", "Table", "digest_of", "load", "check", "summarise"]

MANIFEST = "conformance/MANIFEST.sha256"


@dataclasses.dataclass(frozen=True)
class Case:
    id: str
    verdict: str
    reported: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class Table:
    corpus_manifest_sha256: str
    produced_by: str
    cases: tuple[Case, ...]
    digest: str


def digest_of(cases) -> str:
    payload = json.dumps([[c.id, c.verdict, sorted(c.reported)] for c in cases],
                         sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def load(path: pathlib.Path) -> Table:
    raw = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    cases = tuple(Case(r["id"], r["verdict"], tuple(sorted(r.get("reported", []))))
                  for r in raw["cases"])
    return Table(raw["corpus"]["manifest_sha256"], raw.get("produced_by", ""), cases, raw["digest"])


def _sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def check(root: pathlib.Path, table: Table, actual: Table) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    checks: list[Check] = []

    want_manifest = _sha256(root / MANIFEST) if (root / MANIFEST).is_file() else None
    if want_manifest is None:
        checks.append(Check("corpus:manifest", UNKNOWN, "%s is missing" % MANIFEST))
    else:
        bound = table.corpus_manifest_sha256 == want_manifest
        checks.append(Check("corpus:bound", PASS if bound else FAIL,
                            "" if bound else "table describes a different corpus"))
    intact = table.digest == digest_of(table.cases)
    checks.append(Check("table:digest", PASS if intact else FAIL,
                        "" if intact else "rows were edited after the table was built"))

    expected = {c.id: c for c in table.cases}
    got = {c.id: c for c in actual.cases}
    missing = sorted(set(expected) - set(got))
    extra = sorted(set(got) - set(expected))
    checks.append(Check("coverage:missing", PASS if not missing else FAIL,
                        "" if not missing else "not answered: %s" % (", ".join(missing[:8]),)))
    checks.append(Check("coverage:extra", PASS if not extra else FAIL,
                        "" if not extra else "answered cases the table does not hold: %s" % (", ".join(extra[:8]),)))

    for cid in sorted(set(expected) & set(got)):
        want, have = expected[cid], got[cid]
        v_ok = want.verdict == have.verdict
        checks.append(Check("verdict:%s" % cid, PASS if v_ok else FAIL,
                            "" if v_ok else "%s vs %s" % (want.verdict, have.verdict)))
        r_ok = tuple(want.reported) == tuple(have.reported)
        checks.append(Check("reasons:%s" % cid, PASS if r_ok else FAIL,
                            "" if r_ok else "%s vs %s" % (list(want.reported), list(have.reported))))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    if any(c.verdict == UNKNOWN for c in checks):
        return BLOCKED, checks
    if not table.cases:
        return BLOCKED, checks + [Check("table:present", UNKNOWN, "the table is empty")]
    return READY, checks


def summarise(table: Table) -> dict[str, int]:
    out = {"cases": len(table.cases)}
    for c in table.cases:
        out[c.verdict] = out.get(c.verdict, 0) + 1
    return out
