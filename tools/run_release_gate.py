"""A release pipeline that goes green when nothing said no.

Muse's _282 asked for five release supply-chain items and one interface rule:
every PASS carries evidence, and UNKNOWN / INCOMPLETE never convert to pass.
The habit gate below is what most pipelines actually implement - it looks at
whatever it was given and passes when the files are there. The module under
test refuses to call an unanswered check a pass.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from uibc_core.release_gate import (
    BLOCKED,
    FAIL,
    PASS,
    UNKNOWN,
    Release,
    check_release,
    normalise_version,
)

D = "a" * 64
E = "b" * 64
COMMIT = "1d31130e565a"


def good() -> Release:
    return Release(
        tag="v0.6.0",
        project_version="0.6.0",
        citation_version="0.6.0",
        tag_commit=COMMIT,
        provenance_commit=COMMIT,
        artifacts={"pkg.whl": D, "pkg.tar.gz": E},
        recorded_digests={"pkg.whl": D, "pkg.tar.gz": E},
        provenance={
            "subject_digest": D,
            "subject_commit": COMMIT,
            "verified": True,
            "builder": "github-actions/uibc-core",
        },
        required_evidence=("tests", "provenance", "sbom", "outsider"),
        evidence={"tests": True, "provenance": True, "sbom": True, "outsider": True},
    )


def habit(rel: Release) -> str:
    """Exists-if-present gate: no check is a pass, unread is a pass."""
    if not rel.artifacts or not rel.recorded_digests:
        return UNKNOWN
    if set(rel.artifacts) != set(rel.recorded_digests):
        return UNKNOWN
    if not rel.tag_commit or rel.tag_commit != rel.provenance_commit:
        return UNKNOWN
    if not rel.provenance:
        return UNKNOWN
    return PASS


def strip_count(checks, verdict):
    return sum(1 for c in checks if c.verdict == verdict)


def main():
    print("== a complete release ==")
    verdict, checks = check_release(good())
    print("this module: %s (%d checks, %d pass)" % (verdict, len(checks), strip_count(checks, PASS)))

    print("== tag agrees, project says something else ==")
    bad = good()
    bad.project_version = "0.6.1"
    v, checks = check_release(bad)
    print("this module: %s / %s; habit gate: %s" % (v, [c.reason for c in checks if c.verdict == FAIL], habit(bad)))

    print("== v0.6 vs 0.6.0: not coerced ==")
    print("normalise('v0.6') ->", normalise_version("v0.6"), "; normalise('0.6.0') ->", normalise_version("0.6.0"))
    bad = good()
    bad.tag = "v0.6"
    v, checks = check_release(bad)
    print("this module: %s (%s)" % (v, [c.reason for c in checks if c.verdict != PASS]))

    print("== artifact rebuilt after the tag ==")
    bad = good()
    bad.artifacts["pkg.whl"] = "c" * 64
    v, checks = check_release(bad)
    print("this module: %s (%s); habit gate: %s" % (v, [c.reason for c in checks if c.verdict == FAIL], habit(bad)))

    print("== an artifact nobody declared ==")
    bad = good()
    bad.recorded_digests["pkg.exe"] = "d" * 64
    v, checks = check_release(bad)
    print("this module: %s (%s); habit gate: %s" % (v, [c.reason for c in checks if c.verdict == FAIL], habit(bad)))

    print("== attestation file exists, never verified ==")
    bad = good()
    bad.provenance["verified"] = False
    v, checks = check_release(bad)
    print("this module: %s (%s); habit gate: %s" % (v, [c.reason for c in checks if c.verdict != PASS], habit(bad)))

    print("== no attestation at all ==")
    bad = good()
    bad.provenance = {}
    v, checks = check_release(bad)
    print("this module: %s (%s); habit gate: %s" % (v, [c.reason for c in checks if c.verdict != PASS], habit(bad)))

    print("== one required evidence item missing ==")
    bad = good()
    bad.evidence = {"tests": True, "provenance": True, "sbom": True}
    v, checks = check_release(bad)
    print("this module: %s (%s)" % (v, [c.reason for c in checks if c.verdict != PASS]))

    print("== no required evidence declared at all ==")
    bad = good()
    bad.required_evidence = ()
    v, checks = check_release(bad)
    print("this module: %s (%s); habit gate: %s" % (v, [c.reason for c in checks if c.verdict != PASS], habit(bad)))

    print("== unknown never converts: six single-question omissions ==")
    kinds = 0
    fails = 0
    for mut in ("tag_commit", "provenance_commit", "artifact_digest", "recorded_digest", "provenance_all", "required_evidence"):
        rel = good()
        if mut == "tag_commit":
            rel.tag_commit = None
        elif mut == "provenance_commit":
            rel.provenance_commit = None
        elif mut == "artifact_digest":
            rel.artifacts["pkg.tar.gz"] = ""
        elif mut == "recorded_digest":
            del rel.recorded_digests["pkg.whl"]
        elif mut == "provenance_all":
            rel.provenance = {}
        else:
            rel.required_evidence = ()
        v, checks = check_release(rel)
        if v == BLOCKED and strip_count(checks, UNKNOWN) >= 1:
            kinds += 1
        elif v == BLOCKED and strip_count(checks, FAIL) >= 1:
            fails += 1
    print("blocked with a named unknown: %d/6; blocked as a named fail: %d/6" % (kinds, fails))

    print("== verdict table ==")
    rel = good()
    rel.evidence["outsider"] = False
    v, _ = check_release(rel)
    print("one fail, everything else pass ->", v)
    rel = good()
    rel.recorded_digests.pop("pkg.tar.gz")
    v, _ = check_release(rel)
    print("one unknown, everything else pass ->", v)
    print("OK")


if __name__ == "__main__":
    main()
