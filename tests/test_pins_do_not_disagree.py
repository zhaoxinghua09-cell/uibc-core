"""The repository must not contradict itself about a version.

Measured 2026-12-08: `anchors/pins/uibc-conformance-0.5.4.sha256` holds 359,697 / f0cb9293…,
and `anchors/pins/uibc-release-uibc-conformance-0.5.4.json` records the release asset at
359,714 / 285919ff… - the same directory, two files, two answers, recorded a week apart and
never compared. This test compares them.

0.5.4 is a known divergence, accepted only by name and only while the page that explains it
exists. Repair it (re-upload, or pin the published bytes) and this test goes red until the
exception is removed - which is the point: the exception cannot outlive the fact.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PINS = os.path.join(ROOT, "anchors", "pins")
PAGE = os.path.join(ROOT, "docs", "PIN-VS-RELEASE.md")
CONF = "uibc-conformance-"
REL = "uibc-release-uibc-conformance-"
KNOWN_DIVERGENCE = {"0.5.4"}


def conf_digest(version):
    path = os.path.join(PINS, CONF + version + ".sha256")
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and len(line.split()) >= 2:
            return line.split()[0]
    return None


def release_digest(version):
    path = os.path.join(PINS, REL + version + ".json")
    if not os.path.isfile(path):
        return None
    doc = json.load(open(path, encoding="utf-8"))
    for asset in doc.get("assets", []):
        if asset["name"].endswith(".zip"):
            return asset["sha256"]
    return None


def pairs():
    if not os.path.isdir(PINS):
        return []
    out = []
    for name in sorted(os.listdir(PINS)):
        if name.startswith(REL) and name.endswith(".json"):
            v = name[len(REL):-len(".json")]
            if os.path.isfile(os.path.join(PINS, CONF + v + ".sha256")):
                out.append((v, conf_digest(v), release_digest(v)))
    return out


def test_every_version_has_one_answer():
    for v, a, b in pairs():
        if v in KNOWN_DIVERGENCE:
            continue
        assert a == b, "%s: conformance pin %s, release pin %s" % (v, a[:16], (b or "-")[:16])


def test_the_known_divergence_is_still_the_only_one_and_still_explained():
    diverging = {v for v, a, b in pairs() if a != b}
    assert diverging == KNOWN_DIVERGENCE, "divergence set moved: %s" % sorted(diverging)
    text = open(PAGE, encoding="utf-8").read()
    for v in diverging:
        assert conf_digest(v)[:16] in text and release_digest(v)[:16] in text, \
            "%s diverges and no page says so" % v
