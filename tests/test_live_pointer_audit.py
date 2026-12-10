"""The old repository name must not survive in a command a reader will paste.

`docs/live-pointer-audit.json` is produced by `tools/live_pointer_audit.py`, which
gives every occurrence of the old slug one of four classes: identifier (a name,
not an address -- the MCP registry name, a JSON-Schema $id, a Software Heritage
origin, an anchored pin), record (a measurement that happened before the move),
live-command (a command a reader pastes today), live-other (a pointer that still
needs a decision).

The redirect makes a wrong pointer look like a working one, so this is not a
style rule: the test fails when a pasted command still ends up on the old name.

Two of these tests used to depend on the corpus, and one of them said so only
after the fact: a source distribution has no `.git`, so `git ls-files` returned
nothing, the scan found no occurrence, and the "classes do not collapse" test
failed with `assert 0 > 0` -- reading "there was nothing to classify" as "the
classifier collapsed". The `sdist-self-check` job reported it. `classify()` is a
pure function of (path, line), so it is tested on lines now, and the corpus gets
its own test that an empty one is not reported as a clean result.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import live_pointer_audit as a  # noqa: E402

OLD = a.OLD
CLONE = "git clone https://github.com/%s" % OLD


def _hits():
    return a.scan()


def test_no_live_command_points_at_the_old_name():
    hits = _hits()
    assert a.LAST.get("files"), (
        "the scan read no files, so a pass here would prove nothing: %r" % (a.LAST,))
    commands = [h for h in hits if h["class"] == "live-command"]
    assert commands == [], "a pasted command still reaches %s: %s" % (
        OLD, [(h["file"], h["line"]) for h in commands])


def test_each_class_is_reachable():
    """A classifier that put everything in one class would pass the test above.

    Tested on lines, not on the corpus: a corpus can be absent (sdist, tarball),
    a function cannot.
    """
    assert a.classify("docs/evidence/2026-11-19-replay.md", CLONE) == "record"
    assert a.classify("docs/RUN-RECORD-linux-20261119.md", CLONE) == "record"
    assert a.classify("INSTALL.md", "io.github.%s" % OLD) == "identifier"
    assert a.classify("interop/x.schema.json", '"$id": "https://x/%s"' % OLD) == "identifier"
    assert a.classify("INSTALL.md", CLONE) == "live-command"
    assert a.classify("docs/ONE-PAGER.html", "see https://github.com/%s" % OLD) == "live-other"
    seen = {a.classify("INSTALL.md", s) for s in
            ("io.github.%s" % OLD, CLONE, "see https://github.com/%s" % OLD)}
    assert seen == {"identifier", "live-command", "live-other"}


def test_a_tree_with_no_index_is_not_reported_as_clean(tmp_path, monkeypatch, capfd):
    """An sdist has no `.git`; the absence of hits there is not a measurement."""
    monkeypatch.setattr(a, "HERE", str(tmp_path))
    monkeypatch.setattr(a, "LEDGER", str(tmp_path / "ledger.json"))
    (tmp_path / "README.md").write_text("# nothing to see\n", encoding="utf-8")

    assert a.scan() == []
    assert a.LAST["source"] == "filesystem-walk"
    code = a.main(["--json"])
    out = capfd.readouterr().out
    assert code == 7, "a walk with no hits must not exit 0; got %d" % code
    led = json.loads(out[out.index("{"):])
    assert led["corpus"]["measured"] is False

    (tmp_path / "INSTALL.md").write_text(CLONE + "\n", encoding="utf-8")
    assert a.scan()[0]["class"] == "live-command"
    assert a.main([]) == 1


def test_the_ledger_is_a_snapshot_of_a_run_that_happened():
    path = os.path.join(ROOT, "docs", "live-pointer-audit.json")
    assert os.path.isfile(path), "run: python3 tools/live_pointer_audit.py --write"
    led = json.load(open(path, encoding="utf-8"))
    assert led["old"] == a.OLD and led["new"] == a.NEW
    assert led["occurrences"] == len(led["live"]) + sum(
        v for k, v in led["classes"].items() if not k.startswith("live"))
    assert led["classes"].get("live-command", 0) == 0, (
        "the ledger must be written after the fix, not before it")
    assert led.get("corpus", {}).get("source") == "git-index", (
        "the committed ledger must come from a clone, not from a distribution")
    assert led["corpus"]["measured"] is True and led["corpus"]["files"] > 0


def test_no_live_pointer_is_left_without_a_reason():
    """The count is not the point: the point is that every remaining one was judged.

    A pointer that merely survives because nobody looked is indistinguishable,
    from the outside, from one that was checked and kept on purpose. So the
    decision has to be written down with a reason, and the reason has to be
    attached to the exact text it is about -- otherwise the entry goes stale the
    first time that line is edited and the file starts claiming things that are
    no longer on disk.
    """
    hits = a.scan()
    live = [h for h in hits if h["class"].startswith("live")]
    undecided = [h for h in live if h.get("decision") != "keep"]
    assert not undecided, "undecided live pointer(s): %s" % [
        "%s:%d" % (h["file"], h["line"]) for h in undecided]
    assert all(h.get("why") and len(h["why"]) > 20 for h in live), (
        "a reason shorter than a sentence is a shrug")

    keeps = a.load_dispositions()
    stale, _ = a.judge_keeps(keeps, live, set(a.LAST.get("corpus_files") or ()))
    assert not stale, "keep entries that no longer match any line: %s" % [
        k.get("file") for k in stale]


def test_a_new_live_pointer_switches_the_exit_code_to_undecided():
    """If a document starts naming the old slug in a live way, nobody decided that."""
    led = json.load(open(os.path.join(ROOT, "docs", "live-pointer-audit.json"),
                        encoding="utf-8"))
    assert led["dispositions"]["undecided"] == 0
    assert led["dispositions"]["stale"] == []
    assert led["dispositions"]["keep"] == led["classes"].get("live-other", 0), (
        "every live-other hit must be one of the keeps; the ledger records both")


def test_a_keep_for_a_file_that_is_not_here_is_out_of_scope_not_stale():
    """A wheel ships a subset, and that is not an edit to the line.

    Both branches are asserted, because a rule that excused every keep would pass
    the first one: the file present with its line rewritten is still stale.
    """
    why = "a reason longer than a shrug, written down once"
    keeps = [{"file": "gone.md", "text": a.OLD, "why": why},
             {"file": "rewritten.md", "text": a.OLD, "why": why},
             {"file": "unchanged.md", "text": a.OLD, "why": why}]
    live = [{"file": "unchanged.md", "class": "live-other", "why": why,
             "text": a.OLD, "line": 1}]
    present = {"rewritten.md", "unchanged.md"}
    stale, oos = a.judge_keeps(keeps, live, present)
    assert [k["file"] for k in stale] == ["rewritten.md"], stale
    assert [k["file"] for k in oos] == ["gone.md"], oos
