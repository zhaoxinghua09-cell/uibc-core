"""The platform probe has to be able to say "the letter is now wrong".

A tool that only ever prints OK is not a check. These three tests pin the
directions that matter:

  1. the recorded observations, as committed, pass offline
  2. a record whose "invalid input" rows no longer show 200+success:true
     fails, and the failure names the reason rather than a count
  3. the generated page must carry the count it quotes, the timestamp, and the
     `facts: current` marker -- otherwise a stale page would be quoted silently
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import probe_didcn_platform as probe  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORD = os.path.join(REPO, "docs", "didcn-probe.json")
PAGE = os.path.join(REPO, "docs", "DIDCN-PROBE.md")


def _rec():
    return json.load(open(RECORD, encoding="utf-8"))


def test_the_recorded_probe_is_consistent():
    problems, verdict = probe.check(_rec())
    assert problems == [], problems
    assert verdict["accepted_as_success"] >= 1
    assert verdict["vc_skipped"] == verdict["accepted_as_success"]


def test_a_record_that_stopped_holding_is_rejected():
    rec = _rec()
    for row in rec["rows"]:
        if row["case"] != "empty string":
            row["success"] = False
            row["code"] = 400
    problems, verdict = probe.check(rec)
    assert verdict["accepted_as_success"] == 0
    assert any("no longer true" in p for p in problems), problems


def test_the_page_quotes_what_the_record_measured():
    rec = _rec()
    verdict = probe.verdict(rec)
    text = open(PAGE, encoding="utf-8").read()
    assert rec["probed_at"] in text
    assert "facts: current" in text
    assert "%d of %d" % (verdict["accepted_as_success"], verdict["invalid_cases"]) in text
    assert "vcVerificationStatus" in text or "vcVerificationStatus" in text.replace("`", "")


def test_one_code_one_agent_is_actually_pressed():
    """GB/Z 185.2 6 d). A check that never resolves anything proves nothing."""
    uni = os.path.join(REPO, "docs", "didcn-uniqueness.json")
    rec = json.load(open(uni, encoding="utf-8"))
    problems, u = probe.check_uniqueness(rec)
    assert problems == [], problems
    assert len(u["repeat"]) >= 1, "no code was resolved twice"
    assert u["holds"] is True

    rec["duplicates"] = ["did:cn:dupe:x"]
    problems, _ = probe.check_uniqueness(rec)
    assert any("appear twice" in p for p in problems), problems


def test_an_offline_verdict_names_the_record_it_read(capsys):
    """An `OK` from an offline check must carry the record's date.

    On 2026-12-12 the live endpoint answered 503 to every call while this check
    still printed a bare OK: the stored record was self-consistent, the platform
    was not reachable. The date in the verdict is what stops the first reading
    from being taken as the second.
    """
    code = probe.main(["--check-uniqueness", "--uniq-json",
                       os.path.join(REPO, "docs", "didcn-uniqueness.json")])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "UNIQUENESS CHECK OK" in out
    assert "2026-11-26T10:49:30Z" in out
    assert "not a live check" in out


def test_a_record_without_a_date_says_so_instead_of_dating_itself(tmp_path, capsys):
    rec = json.load(open(os.path.join(REPO, "docs", "didcn-uniqueness.json"), encoding="utf-8"))
    rec.pop("probed_at")
    path = tmp_path / "u.json"
    path.write_text(json.dumps(rec), encoding="utf-8")
    code = probe.main(["--check-uniqueness", "--uniq-json", str(path)])
    out = capsys.readouterr().out
    assert code == 0
    assert "unknown time" in out, out


def test_the_probe_verdict_also_names_its_record(capsys):
    code = probe.main(["--check"])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "PROBE CHECK OK" in out
    assert _rec()["probed_at"] in out
    assert "not a live check" in out
