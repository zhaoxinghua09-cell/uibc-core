"""The preflight, checked without a network and without a credential.

Round 84 exists because five delivery notes retyped the same sentence - "push failed,
seventeen commits ahead" - and a sentence retyped from memory is not a reading. The tests
below hold the tool to the two rules the sentence never had:

1. **`unknown` never becomes `ready`.** A machine that cannot reach the remote, or cannot
   tell whose credential it holds, is not a machine that may push.
2. **it never pushes.** Not with a flag, not "just a dry run" - the recorded commands are
   inspected and `git push` must not be one of them.

The default runner is replaced everywhere, so these tests answer on a host that has no
token, no credential store, and no route to GitHub.
"""

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import push_readiness as pr  # noqa: E402


class Recorder(object):
    """A stand-in for subprocess.run that answers by argv and remembers every call."""

    def __init__(self, answers=None, default=(1, "", "not configured")):
        self.answers = answers or {}
        self.default = default
        self.calls = []

    def __call__(self, argv, cwd, env=None, stdin=None):
        self.calls.append(list(argv))
        for key, value in self.answers.items():
            if key in " ".join(argv):
                return value
        return self.default

    def git_subcommands(self):
        return [c[1] for c in self.calls if c and c[0] == "git" and len(c) > 1]


HAPPY = {
    "remote get-url": (0, "git@github.com:UIBC/uibc-core.git\n", ""),
    "ls-remote": (0, "127433cf5ca6bc110e476f36facc615a6975d2be\trefs/heads/b\n", ""),
    "rev-parse HEAD": (0, "ece393bca3b3a5fb2d7baa502063c760c9bbe8ed\n", ""),
    "rev-parse --abbrev-ref": (0, "b\n", ""),
    "cat-file": (0, "", ""),
    "rev-list": (0, "17\n", ""),
    "config credential.helper": (0, "manager\n", ""),
    "credential fill": (0, "password=tok\n", ""),
}


def test_a_ready_answer_needs_a_credential_a_reachable_remote_and_a_matching_account():
    rec = Recorder(dict(HAPPY, **{"pre_push_gate": (0, "remote_owner=uibc  credential_login=uibc  -> OK", "")}))
    report = pr.assess(cwd="/repo", branch="b", env={}, run=rec, home="/nonexistent")
    assert report["verdict"] == "ready", report["blocked_by"]
    assert report["blocked_by"] == []
    assert report["ahead"]["commits"] == 17, "the count is a reading, not a guess"


def test_a_remote_that_cannot_be_reached_is_blocked_not_ready():
    rec = Recorder({"remote get-url": (0, "git@github.com:UIBC/uibc-core.git\n", ""),
                    "ls-remote": (1, "", "Could not resolve host: github.com"),
                    "pre_push_gate": (0, "-> OK", "")},
                   default=(0, "", ""))
    report = pr.assess(cwd="/repo", branch="b",
                       env={"GITHUB_TOKEN": "tok"}, run=rec, home="/nonexistent")
    assert report["remote_head"]["state"] == "unknown"
    assert report["verdict"] == "blocked"
    assert "remote_unreachable" in report["blocked_by"], report["blocked_by"]


def test_no_credential_is_a_named_reason_and_the_gate_is_not_even_consulted():
    rec = Recorder(dict(HAPPY, **{"credential fill": (0, "", ""), "pre_push_gate": (0, "-> OK", "")}))
    report = pr.assess(cwd="/repo", branch="b", env={}, run=rec, home="/nonexistent")
    assert report["credential"]["state"] == "absent"
    assert report["blocked_by"] == ["no_credential"]
    assert "pre_push_gate" not in rec.git_subcommands()
    assert not any("pre_push_gate.py" in " ".join(c) for c in rec.calls), (
        "with nothing to identify, asking the gate would only produce a second absence")


def test_a_token_can_exist_and_the_account_can_still_be_wrong():
    rec = Recorder(dict(HAPPY, **{"pre_push_gate": (
        1, "GATE FAIL: this credential belongs to 'other', but the remote belongs to 'uibc'", "")}))
    report = pr.assess(cwd="/repo", branch="b", env={"GITHUB_TOKEN": "tok"},
                       run=rec, home="/nonexistent")
    assert report["credential"]["state"] == "present"
    assert report["account"]["state"] == "mismatch"
    assert report["blocked_by"] == ["account_mismatch"]
    assert report["verdict"] == "blocked"


def test_the_ahead_count_says_unknown_when_the_remote_objects_are_missing():
    rec = Recorder(dict(HAPPY, **{"cat-file": (1, "", ""), "pre_push_gate": (0, "-> OK", "")}))
    report = pr.assess(cwd="/repo", branch="b", env={"GITHUB_TOKEN": "tok"},
                       run=rec, home="/nonexistent")
    ahead = report["ahead"]
    assert ahead["state"] == "unknown" and ahead["commits"] is None
    assert "fetch" in ahead["why"], "the reason has to name what would fix it"
    assert report["verdict"] == "ready", (
        "counting is advisory: the lease needs the sha, and the sha came from ls-remote")


def test_a_branch_that_is_not_on_the_remote_is_absent_not_unknown():
    rec = Recorder(dict(HAPPY, **{"ls-remote": (0, "", ""), "pre_push_gate": (0, "-> OK", "")}))
    report = pr.assess(cwd="/repo", branch="b", env={"GITHUB_TOKEN": "tok"},
                       run=rec, home="/nonexistent")
    assert report["remote_head"]["state"] == "absent"
    assert report["ahead"]["state"] == "unknown"
    assert "remote_unreachable" not in report["blocked_by"], (
        "a new branch is not an unreachable remote; the first push is allowed to create it")


def test_the_tool_never_pushes():
    rec = Recorder(dict(HAPPY, **{"pre_push_gate": (0, "-> OK", "")}))
    for env in ({}, {"GITHUB_TOKEN": "tok"}):
        pr.assess(cwd="/repo", branch="b", env=env, run=rec, home="/nonexistent")
    assert "push" not in rec.git_subcommands(), rec.git_subcommands()
    assert not any("git-upload-pack" in " ".join(c) for c in rec.calls)
    assert not any(c[:2] == ["git", "remote"] and "set-url" in c for c in rec.calls), (
        "a preflight that edits the remote is not a preflight")


def test_the_states_are_only_the_three_words_and_the_account_has_its_own_four():
    rec = Recorder(dict(HAPPY, **{"pre_push_gate": (1, "-> MISMATCH", "")}))
    report = pr.assess(cwd="/repo", branch="b", env={}, run=rec, home="/nonexistent")
    for key in ("remote_head", "ahead", "credential"):
        assert report[key]["state"] in ("present", "absent", "unknown"), (key, report[key])
    assert report["account"]["state"] in ("absent", "match", "mismatch", "unresolved"), (
        "unresolved is the fourth: the gate reads only git's stored credential")
    assert report["gates"]["gate_tool"] in ("present", "absent")
    assert report["gates"]["hook"] in ("present", "absent")


def test_the_report_carries_exactly_the_keys_this_note_promised():
    rec = Recorder(dict(HAPPY, **{"pre_push_gate": (0, "-> OK", "")}))
    report = pr.assess(cwd="/repo", branch="b", env={"GITHUB_TOKEN": "tok"},
                       run=rec, home="/nonexistent")
    assert set(report) == {"schema", "branch", "verdict", "blocked_by", "remote_url",
                           "local_head", "remote_head", "ahead", "credential", "account",
                           "gates"}
    assert report["schema"] == "uibc-push-readiness/2"
    assert json.dumps(report), "the report has to survive being written out"


def test_exit_codes_are_zero_three_and_two():
    ready = Recorder(dict(HAPPY, **{"pre_push_gate": (0, "-> OK", "")}))
    blocked = Recorder(dict(HAPPY, **{"credential fill": (0, "", "")}))
    argv = ["--branch", "b"]
    saved = pr._run
    try:
        pr._run = ready
        assert pr.main(argv) == 0
        pr._run = blocked
        assert pr.main(argv) == 3
        pr._run = blocked
        assert pr.main(["--bogus"]) == 2
        assert pr.main(["--nope", "x"]) == 2
    finally:
        pr._run = saved


def _this_tree_is_a_checkout():
    """Whether the tree under test is a git work tree at all.

    The `sdist-self-check` job unpacks the source archive and runs the whole suite from it.
    An archive has no `.git`, so it has no branch and no heads: asking it whether "the reading
    this repository carries still holds" cannot be answered there, and answering "no" would
    describe the archive, not the repository. The measured consequence (run 48937859705): the
    three tests below reported `this tree is 'HEAD'` and `local_head=unknown`, which reads like
    a broken repository and was in fact a correctly detected non-repository.
    """
    import subprocess
    try:
        out = subprocess.run(["git", "-C", ROOT, "rev-parse", "--is-inside-work-tree"],
                             capture_output=True, text=True)
    except (OSError, subprocess.SubprocessError):
        return False
    return out.returncode == 0 and out.stdout.strip() == "true"


NOT_A_CHECKOUT = ("this tree is a source archive with no .git, so there is no branch and no "
                  "heads to hold a reading about; the repository is checked in a clone")


@pytest.mark.skipif(not _this_tree_is_a_checkout(), reason=NOT_A_CHECKOUT)
def test_the_real_repository_answers_with_a_named_reason_or_ready():
    """No assertion about *which* - the credential may come back tomorrow.

    What is asserted is that the answer is one of the two, and that a blocked answer
    names at least one reason. That is the whole difference from the retyped sentence.
    """
    report = pr.assess(cwd=ROOT)
    assert report["verdict"] in ("ready", "blocked")
    if report["verdict"] == "blocked":
        assert report["blocked_by"], "a blocked verdict without a reason is the old sentence"
    assert report["local_head"]["state"] == "present"


def test_the_dated_reading_on_disk_is_still_machine_readable():
    """The reading a round quotes has to be a file a machine can re-parse, not prose.

    This is the one axis the five competitor repositories came out at 0/5 on (round 84):
    none of them keeps a dated measurement of its own state in the tree. Keeping it here
    means the next round cannot retype the numbers - it has to agree with this file or
    change it.
    """
    path = os.path.join(ROOT, "docs", "push-readiness-20261211.json")
    assert os.path.exists(path), "the reading this round quotes is not on disk"
    doc = json.load(open(path, encoding="utf-8"))
    assert doc["schema"] == "uibc-push-readiness/2"
    assert doc["verdict"] in ("ready", "blocked")
    assert isinstance(doc["blocked_by"], list)
    known = {"remote_url_unreadable", "remote_unreachable", "no_credential", "account_mismatch"}
    assert set(doc["blocked_by"]) <= known, (
        "a reason outside the vocabulary cannot be looked up by the next round")
    if doc["verdict"] == "blocked":
        assert doc["blocked_by"]


# --------------------------------------------------------------------------------------
# Round 85: a reading that is on disk can be read back. The tests below are about the two
# questions a stranger asks - "does this document contradict itself?" and "what moved?"
# --------------------------------------------------------------------------------------

def _reading(tmp_path, **changes):
    """A real report from the fake runner, optionally doctored, written to disk."""
    rec = Recorder(dict(HAPPY, **{"credential fill": (0, "", ""), "pre_push_gate": (0, "-> OK", "")}))
    doc = pr.assess(cwd="/repo", branch="b", env={}, run=rec, home="/nonexistent")
    doc.update(changes)
    path = tmp_path / "reading.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return doc, str(path)


def _current(**changes):
    rec = Recorder(dict(HAPPY, **{"credential fill": (0, "", ""), "pre_push_gate": (0, "-> OK", "")}))
    doc = pr.assess(cwd="/repo", branch="b", env={}, run=rec, home="/nonexistent")
    doc.update(changes)
    return doc


def test_a_reading_that_agrees_with_itself_and_this_tree_holds(tmp_path):
    doc, path = _reading(tmp_path)
    result = pr.check(path, _current())
    assert result["result"] == "HOLDS", result["problems"]
    assert all(r["class"] == "same" for r in result["rows"])


def test_a_ready_verdict_that_names_a_reason_is_refused_not_read(tmp_path):
    doc, path = _reading(tmp_path)
    doc["verdict"] = "ready"
    path = tmp_path / "doctored.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    result = pr.check(str(path), _current())
    assert result["result"] == "REFUSED"
    assert any("ready" in p and "blocked_by" in p for p in result["problems"]), result["problems"]


def test_a_blocked_verdict_with_no_reason_is_refused(tmp_path):
    doc, path = _reading(tmp_path, verdict="blocked", blocked_by=[])
    result = pr.check(path, _current())
    assert result["result"] == "REFUSED"
    assert any("no reason" in p for p in result["problems"]), result["problems"]


def test_a_reason_outside_the_vocabulary_is_refused(tmp_path):
    doc, path = _reading(tmp_path, blocked_by=["something_i_felt"])
    result = pr.check(path, _current())
    assert result["result"] == "REFUSED"
    assert any("vocabulary" in p for p in result["problems"]), result["problems"]


def test_a_reason_that_contradicts_the_facts_beside_it_is_refused(tmp_path):
    # says "no credential" while carrying one in the same document
    doc, path = _reading(tmp_path)
    doc["credential"] = dict(doc["credential"], state="present", env_token="GITHUB_TOKEN")
    path2 = tmp_path / "contradiction.json"
    path2.write_text(json.dumps(doc), encoding="utf-8")
    result = pr.check(str(path2), _current())
    assert result["result"] == "REFUSED"
    assert any("no_credential" in p for p in result["problems"]), result["problems"]

    # says "account mismatch" while the account field says match
    doc2, path3 = _reading(tmp_path, blocked_by=["account_mismatch"])
    doc2["account"] = dict(doc2["account"], state="match", line="-> OK")
    p3 = tmp_path / "contradiction2.json"
    p3.write_text(json.dumps(doc2), encoding="utf-8")
    result = pr.check(str(p3), _current())
    assert result["result"] == "REFUSED"


def test_a_missing_or_extra_key_is_refused_because_the_next_round_cannot_look_it_up(tmp_path):
    doc, path = _reading(tmp_path)
    del doc["gates"]
    p1 = tmp_path / "missing.json"
    p1.write_text(json.dumps(doc), encoding="utf-8")
    assert pr.check(str(p1), _current())["result"] == "REFUSED"

    doc2, path2 = _reading(tmp_path, unrecorded_field="a guess")
    p2 = tmp_path / "extra.json"
    p2.write_text(json.dumps(doc2), encoding="utf-8")
    result = pr.check(str(p2), _current())
    assert result["result"] == "REFUSED"
    assert any("unknown key" in p for p in result["problems"]), result["problems"]


def test_a_reading_taken_on_another_branch_is_refused(tmp_path):
    doc, path = _reading(tmp_path, branch="some-other-branch")
    result = pr.check(path, _current())
    assert result["result"] == "REFUSED"
    assert any("branch" in p for p in result["problems"]), result["problems"]


def test_the_two_counters_drift_and_the_rest_is_labelled_when_it_moves(tmp_path):
    doc, path = _reading(tmp_path)
    doc["local_head"] = dict(doc["local_head"], sha="0" * 40)
    doc["ahead"] = dict(doc["ahead"], commits=3)
    doc["verdict"] = "ready"
    doc["blocked_by"] = []
    doc["credential"] = dict(doc["credential"], state="present", env_token="GITHUB_TOKEN")
    p = tmp_path / "moved.json"
    p.write_text(json.dumps(doc), encoding="utf-8")

    result = pr.check(str(p), _current())
    assert result["result"] == "HOLDS", (
        "a state that moved is not a lie: the reading was honest when it was written")
    cls = {r["field"]: r["class"] for r in result["rows"]}
    assert cls["local_head"] == "drift_by_design"
    assert cls["ahead"] == "drift_by_design"
    assert cls["verdict"] == "liable_to_change"
    assert cls["credential"] == "liable_to_change"
    assert cls["schema"] == "same"


def test_a_file_that_is_not_json_is_refused_with_the_reason(tmp_path):
    p = tmp_path / "not.json"
    p.write_text("push failed, seventeen commits ahead", encoding="utf-8")
    result = pr.check(str(p), _current())
    assert result["result"] == "REFUSED"
    assert any("not json" in s for s in result["problems"]), result["problems"]


# Which fields a different machine may answer differently and still be telling the truth.
# The recorded reading was taken on a workstation with no credential store; a CI runner may
# carry a token in its env, or a helper, or neither, so `credential`, `account` and `gates`
# answer for that runner rather than for this repository. Measured on run 48937859705
# (test-macos): the same file, byte for byte, moved `credential` on macOS and did not on
# Linux -- which is the machine difference being reported as a lie about the repository.
RUNNER_LOCAL = ("credential", "account", "gates")
RUNNER_LOCAL_STATES = ("present", "absent", "unknown")


def _live_reading_is_self_consistent():
    """The three runner-local fields may differ from the file, but not arbitrarily: what this
    machine says about its own credential has to agree with the verdict it draws from it."""
    doc = pr.assess(cwd=ROOT)
    assert doc["credential"]["state"] in RUNNER_LOCAL_STATES, doc["credential"]
    assert doc["account"]["state"] in RUNNER_LOCAL_STATES, doc["account"]
    if doc["credential"]["state"] == "present":
        assert "no_credential" not in doc["blocked_by"], (
            "a machine holding a credential that still calls itself blocked for no credential "
            "is the sentence this tool exists to stop")
    return doc


def _ancestor(sha, head="HEAD"):
    """Is `sha` behind or equal to `head` in this repo? Used to decide whether a moved remote
    head was produced by our own pushes or by somebody else."""
    import subprocess
    rc = subprocess.run(["git", "-C", ROOT, "merge-base", "--is-ancestor", sha, head],
                        capture_output=True, text=True).returncode
    return rc == 0


@pytest.mark.skipif(not _this_tree_is_a_checkout(), reason=NOT_A_CHECKOUT)
def test_the_reading_this_repository_carries_still_holds_against_this_tree():
    """The branch was pushed on 2026-12-12: `127433cf..5713dda5` (52 commits), then
    `5713dda5..99597bec` (the two fixes that push exposed). Every round that commits moves the
    two head counters, so a reading can never again "not move at all" - it would have to be
    regenerated after its own commit, forever. What has to hold is the part a stranger relies
    on: credential, account, gates, remote_url, verdict, blocked_by and branch. The counters
    may move, and a moved `remote_head` is only acceptable when it is a head we produced -
    behind or equal to this tree - rather than somebody else's commit arriving on our branch."""
    path = os.path.join(ROOT, "docs", "push-readiness-20261212.json")
    result = pr.check(path)
    assert result["result"] == "HOLDS", result["problems"]
    moved = {r["field"]: r for r in result["rows"] if r["class"] != "same"}
    allowed = {"local_head", "remote_head", "ahead"} | set(RUNNER_LOCAL)
    assert set(moved) <= allowed, (
        "only the three counters and the three runner-local fields may move, and these moved: "
        "%r" % sorted(moved))
    _live_reading_is_self_consistent()
    if "remote_head" in moved:
        now = moved["remote_head"]["now"].split("sha=")[-1].strip()
        assert _ancestor(now), (
            "a remote head that is not one of our own commits means the branch was written by "
            "someone else: %s" % now)


@pytest.mark.skipif(not _this_tree_is_a_checkout(), reason=NOT_A_CHECKOUT)
def test_a_reading_taken_before_a_push_does_not_pretend_it_was_the_last_word():
    """`push-readiness-20261211.json` says `remote_head=127433cf`, `ahead=32`, and was true when
    it was written. After the push it is stale in exactly three fields, and one of them is not
    drift-by-design: `remote_head` moved because the branch moved. The honest rule is that this
    is allowed only when the remote head now equals the local head - i.e. when a push is what
    happened - and refused otherwise."""
    old = pr.check(os.path.join(ROOT, "docs", "push-readiness-20261211.json"))
    moved = {r["field"]: r for r in old["rows"] if r["class"] != "same"}
    assert set(moved) == {"local_head", "remote_head", "ahead"} or (
        set(moved) - set(RUNNER_LOCAL) == {"local_head", "remote_head", "ahead"}
        and set(moved) <= {"local_head", "remote_head", "ahead"} | set(RUNNER_LOCAL)
    ), moved.keys()
    _live_reading_is_self_consistent()
    assert moved["remote_head"]["class"] == "liable_to_change"
    now = moved["remote_head"]["now"].split("sha=")[-1].strip()
    assert _ancestor(now), (
        "a moved remote head is only explained by one of our own commits: %s" % now)


def test_check_exits_zero_when_it_holds_three_when_it_refuses(tmp_path):
    doc, path = _reading(tmp_path)
    saved = pr._run
    try:
        pr._run = Recorder(dict(HAPPY, **{"credential fill": (0, "", ""),
                                          "pre_push_gate": (0, "-> OK", "")}))
        assert pr.main(["--check", path, "--branch", "b"]) == 0
        doc["verdict"] = "ready"  # now self-contradictory
        p = tmp_path / "bad.json"
        p.write_text(json.dumps(doc), encoding="utf-8")
        assert pr.main(["--check", str(p), "--branch", "b"]) == 3
        assert pr.main(["--check"]) == 2
    finally:
        pr._run = saved


# --------------------------------------------------------------------------------------
# Round 86: the one reason that had no field beside it gets one. Schema /2 records the
# remote's url; /1 files are still read, and a /1 file that names `remote_url_unreadable`
# is refused, because it cannot be tested against anything.
# --------------------------------------------------------------------------------------

def test_the_report_records_the_url_it_read_not_only_the_head():
    rec = Recorder(dict(HAPPY, **{"credential fill": (0, "", ""), "pre_push_gate": (0, "-> OK", "")}))
    doc = pr.assess(cwd="/repo", branch="b", env={}, run=rec, home="/nonexistent")
    assert doc["remote_url"]["state"] == "present"
    assert doc["remote_url"]["url"] == "git@github.com:UIBC/uibc-core.git"


def test_a_two_file_without_the_url_field_is_refused(tmp_path):
    doc, path = _reading(tmp_path)
    del doc["remote_url"]
    p = tmp_path / "missing-url.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    result = pr.check(str(p), _current())
    assert result["result"] == "REFUSED"
    assert any("remote_url" in s for s in result["problems"]), result["problems"]


def test_a_one_file_is_read_as_history_and_a_field_it_could_not_have_is_not_a_lie(tmp_path):
    doc, path = _reading(tmp_path)
    doc["schema"] = "uibc-push-readiness/1"
    del doc["remote_url"]
    p = tmp_path / "legacy.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    result = pr.check(str(p), _current())
    assert result["result"] == "HOLDS", result["problems"]
    assert result.get("legacy") is True
    assert any(r["field"] == "remote_url" for r in result["rows"]), (
        "the row still has to appear: a field that is absent by schema is not invisible")


def test_a_one_file_that_names_url_unreadable_has_nothing_to_be_tested_against(tmp_path):
    doc, path = _reading(tmp_path)
    doc["schema"] = "uibc-push-readiness/1"
    del doc["remote_url"]
    doc["blocked_by"] = ["remote_url_unreadable"]
    p = tmp_path / "legacy-unreadable.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    result = pr.check(str(p), _current())
    assert result["result"] == "REFUSED"
    assert any("test that against" in s for s in result["problems"]), result["problems"]


def test_url_unreadable_is_now_checkable_and_a_present_url_refutes_it(tmp_path):
    doc, path = _reading(tmp_path, blocked_by=["remote_url_unreadable"])
    p = tmp_path / "contradiction.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    result = pr.check(str(p), _current())
    assert result["result"] == "REFUSED"
    assert any("remote_url_unreadable" in s and "present" in s
               for s in result["problems"]), result["problems"]


def test_url_unreadable_with_an_unknown_url_is_consistent(tmp_path):
    doc, path = _reading(tmp_path, blocked_by=["remote_url_unreadable"])
    doc["remote_url"] = {"state": "unknown", "url": None, "why": "fatal: no such remote"}
    p = tmp_path / "unknown-url.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    result = pr.check(str(p), _current())
    assert result["result"] == "HOLDS", result["problems"]


def test_a_schema_this_tool_never_wrote_is_refused(tmp_path):
    doc, path = _reading(tmp_path, schema="uibc-push-readiness/0")
    result = pr.check(path, _current())
    assert result["result"] == "REFUSED"
    assert any("schema" in s for s in result["problems"]), result["problems"]


# --------------------------------------------------------------------------------------
# Round 87: the same rule in a second environment. Two facts were found by asking what a
# runner would answer, and both of them are defects rather than predictions.
# --------------------------------------------------------------------------------------

def _rec(**over):
    """A recorder with the happy answers, overridden one key at a time."""
    answers = dict(HAPPY)
    answers.update(over)
    return Recorder(answers)


GATE_SEES_NOTHING = {"credential fill": (0, "", ""),
                     "pre_push_gate": (1, "GATE FAIL: no credential stored for github.com", "")}


def test_a_token_in_the_environment_is_not_a_mismatch_it_is_a_narrower_gate():
    """The gate reads `git credential fill`. A CI token is not there, so it says none.

    Calling that `mismatch` would name the wrong thing: nothing is wrong with the account
    yet - the gate simply cannot see the credential it is being asked about.
    """
    report = pr.assess(cwd="/repo", branch="b", env={"GITHUB_TOKEN": "s3cr3t"},
                       run=_rec(**GATE_SEES_NOTHING), home="/nonexistent")
    assert report["credential"]["state"] == "present"
    assert report["account"]["state"] == "unresolved"
    assert report["blocked_by"] == ["account_unresolved"]
    assert report["verdict"] == "blocked"
    assert report["account"]["why"], "the narrow gate has to say that it is narrow"


def test_the_three_answers_this_one_command_owes_across_two_environments():
    """No credential, a token the gate cannot see, and a stored credential - three names."""
    for env, expected in (({}, ["no_credential"]),
                          ({"GITHUB_TOKEN": "t"}, ["account_unresolved"])):
        report = pr.assess(cwd="/repo", branch="b", env=env,
                           run=_rec(**GATE_SEES_NOTHING), home="/nonexistent")
        assert report["blocked_by"] == expected, (env, report["blocked_by"])

    ready = pr.assess(cwd="/repo", branch="b", env={},
                      run=_rec(**{"pre_push_gate": (0, "-> OK", "")}), home="/nonexistent")
    assert ready["verdict"] == "ready"


def test_account_unresolved_is_refused_when_the_file_does_not_say_unresolved(tmp_path):
    doc, path = _reading(tmp_path, blocked_by=["account_unresolved"])
    p = tmp_path / "wrong-name.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    result = pr.check(str(p), _current())
    assert result["result"] == "REFUSED"
    assert any("account_unresolved" in s for s in result["problems"]), result["problems"]


def test_the_step_summary_names_the_token_and_never_prints_it():
    report = pr.assess(cwd="/repo", branch="b", env={"GITHUB_TOKEN": "s3cr3t-value"},
                       run=_rec(**GATE_SEES_NOTHING), home="/nonexistent")
    text = pr.render_step_summary(report)
    assert "s3cr3t-value" not in text, "a summary is a public page"
    assert "GITHUB_TOKEN" in text, "the name of where the token came from is the useful part"
    assert "blocked" in text and "account_unresolved" in text
    assert text.count("###") == 1 and "| field | value |" in text


def test_the_step_summary_says_that_blocked_is_not_a_failure():
    blocked = pr.render_step_summary(pr.assess(cwd="/repo", branch="b", env={},
                                               run=_rec(**GATE_SEES_NOTHING),
                                               home="/nonexistent"))
    assert "reading, not a failure" in blocked

    ready = pr.render_step_summary(pr.assess(cwd="/repo", branch="b", env={},
                                             run=_rec(**{"pre_push_gate": (0, "-> OK", "")}),
                                             home="/nonexistent"))
    assert "reading, not a failure" not in ready
    assert "does not push" in ready, "ready must not read as 'it pushed'"


def _ci_steps():
    """Every step in ci.yml as `{run, env, with}`, read without PyYAML.

    Round 90, found only by the first real push in twelve rounds: two tests in this file
    imported `yaml`, the runner does not install PyYAML, and the suite failed there with
    `ModuleNotFoundError: No module named 'yaml'` while passing on a laptop that happened to
    have it. A test that passes only where an undocumented library is installed is measuring
    the laptop, not the workflow. The file is small and machine-written, so a line reader is
    enough - and the test right below pins that it still finds the steps the workflow really
    has, so this cannot silently read an empty list and call that agreement.
    """
    path = os.path.join(ROOT, ".github", "workflows", "ci.yml")
    steps, cur, key_indent, block = [], None, None, None
    for raw in open(path, encoding="utf-8").read().replace("\r\n", "\n").split("\n"):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        marker = raw.lstrip()
        if marker.startswith("- ") and indent <= 8:
            cur = {"run": "", "env": {}, "with": {}}
            steps.append(cur)
            key_indent, block = None, None
            continue
        if cur is None:
            continue
        if block == "run" and indent > key_indent:
            cur["run"] += raw.strip() + "\n"
            continue
        if block in ("env", "with") and indent > key_indent:
            name, _, value = marker.partition(":")
            if not name.startswith("-"):
                cur[block][name.strip()] = value.strip().strip('"')
            continue
        block, key_indent = None, None
        head = marker.split(":")[0]
        if head == "run":
            rest = marker.partition(":")[2].strip()
            if rest and rest not in ("|", ">", "|-", ">-"):
                cur["run"] += rest + "\n"
            block, key_indent = "run", indent
        elif head in ("env", "with"):
            block, key_indent = head, indent
    return steps


@pytest.mark.skipif(not os.path.isdir(os.path.join(ROOT, ".github", "workflows")),
                    reason="sdist does not ship .github/workflows")
def test_ci_runs_the_same_command_and_writes_the_reading_where_a_stranger_can_get_it():
    steps = _ci_steps()

    ask = [s for s in steps if "push_readiness.py --step-summary" in (s.get("run") or "")]
    assert len(ask) == 1, "exactly one step asks the question"
    step = ask[0]
    assert (step.get("env") or {}).get("GITHUB_TOKEN"), (
        "the step has to hand the job's own token over, or it measures a different machine "
        "than the one it runs on")
    run = step["run"]
    assert ">> \"$GITHUB_STEP_SUMMARY\" || true" in run, (
        "a blocked verdict must not fail the job: the exit code belongs to the report")
    assert "push-readiness.json" in run, "the reading has to be written down, not only shown"

    keep = [s for s in steps if (s.get("with") or {}).get("name") == "push-readiness"]
    assert keep, "a summary page is not a file: the reading also has to be an artifact"
    assert "push-readiness.json" in (keep[0]["with"] or {}).get("path", "")


@pytest.mark.skipif(not os.path.isdir(os.path.join(ROOT, ".github", "workflows")),
                    reason="sdist does not ship .github/workflows")
def test_every_flag_the_workflow_uses_is_a_flag_the_tool_accepts():
    """Round 63's defect was a command in CI that the tool did not accept."""
    flags = set()
    for s in _ci_steps():
        for line in (s.get("run") or "").splitlines():
            if "tools/push_readiness.py" in line:
                for word in line.split():
                    if word.startswith("--"):
                        flags.add(word.split("=")[0])
    assert flags, "the workflow no longer calls this tool"
    for flag in flags:
        assert flag in pr.USAGE, "%s is not in %r" % (flag, pr.USAGE)


@pytest.mark.skipif(not os.path.isdir(os.path.join(ROOT, ".github", "workflows")),
                    reason="sdist does not ship .github/workflows")
def test_the_reader_that_replaced_yaml_still_sees_the_workflow():
    """The helper above is only worth having if it finds what is really there. A line reader
    that quietly returns four steps would make the two tests it serves agree with almost
    nothing."""
    steps = _ci_steps()
    assert len(steps) >= 60, len(steps)
    assert any("push_readiness.py --step-summary" in s["run"] for s in steps)
    assert any(s["with"].get("name") == "push-readiness" for s in steps)
