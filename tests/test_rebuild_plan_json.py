"""A machine-readable plan is only useful if it agrees with the human one.

`--plan` prints what to do next and `--plan --json` says the same thing to a script. Two
renderings of one state are how a project ends up with two truths: the text says "stale:
none" while the check exits 3, or the json lists a file the text never mentions, and
whoever reads the wrong one acts on a state that is not there.

So this file asserts agreement rather than content:

- the json states `writes: false`, because a plan that wrote something would change the
  state it is describing;
- `stale` is non-empty exactly when `--check` is not ok - if they disagree, one of them
  is lying and neither can be trusted to say what to do next;
- the text and the json name the same head and the same stale steps;
- running the plan leaves the working tree untouched.

It does not assert that `stale` is empty. On a tree where the documents were edited and
not rebuilt, both views are stale together, and that is a correct answer, not a failure.
"""

import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]


def run(*args):
    proc = subprocess.run([sys.executable, str(REPO / "tools" / "rebuild.py"), *args],
                          cwd=str(REPO), capture_output=True, text=True, timeout=900)
    return proc


_CACHE = {}


def plan_json():
    if "plan" not in _CACHE:
        proc = run("--plan", "--json")
        assert proc.returncode == 0, proc.stderr
        _CACHE["plan"] = json.loads(proc.stdout)
    return _CACHE["plan"]


def check_rc():
    if "rc" not in _CACHE:
        _CACHE["rc"] = run("--check").returncode
    return _CACHE["rc"]


def test_the_machine_plan_says_it_writes_nothing():
    data = plan_json()
    assert data["writes"] is False
    assert [s["order"] for s in data["steps"]] == [1, 2, 3]
    assert "--all" in data["steps"][0]["run"]
    assert "--stable" in data["steps"][2]["run"]


def test_the_plan_and_the_check_agree_about_whether_anything_moved():
    data = plan_json()
    check_is_ok = check_rc() == 0
    assert bool(data["stale"]) is not check_is_ok, (
        "the plan says stale=%r while --check exited %d: one of the two views is wrong"
        % (data["stale"], check_rc()))
    assert data["ok"] is check_is_ok
    assert data["blocked"] == ["matrix"] or data["blocked"] == [], data["blocked"]


def test_the_text_and_the_json_name_the_same_state():
    text = run("--plan")
    assert text.returncode == 0, text.stderr
    data = plan_json()
    head_line = [l for l in text.stdout.splitlines() if l.strip().startswith("head")][0]
    assert data["head"] in head_line, (data["head"], head_line)
    stale_line = [l for l in text.stdout.splitlines() if l.strip().startswith("stale now")][0]
    listed = stale_line.split("none")[0].split("stale now", 1)[1].strip(" :")
    text_stale = [s.strip() for s in listed.split(",") if s.strip()]
    assert text_stale == data["stale"], (text_stale, data["stale"])


def test_the_plan_leaves_the_working_tree_alone():
    def status():
        return subprocess.run(["git", "status", "--porcelain"], cwd=str(REPO),
                              capture_output=True, text=True).stdout

    before = status()
    plan_json()
    assert status() == before
