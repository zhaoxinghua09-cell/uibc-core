# -*- coding: utf-8 -*-
"""The container claim has to survive its own checks.

Order 24 shipped a Dockerfile and a workflow that builds it on every pull
request, and the gate still printed "never built on a machine with a docker
daemon". These tests are about the record that closes that gap, and about the
ways it must fail: a record that describes another tree, a record whose pins
moved, a record that disagrees with the Dockerfile's USER, and a record that
admits a failed step.
"""
import json
import os
import sys


_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (_ROOT,):
    if p not in sys.path:
        sys.path.insert(0, p)

from uibc_core import container_evidence as ce  # noqa: E402


def _tree(tmp_path):
    (tmp_path / "docker").mkdir()
    (tmp_path / "uibc_core").mkdir()
    (tmp_path / "governance" / "docker").mkdir(parents=True)
    (tmp_path / "docker" / "Dockerfile").write_text(
        "FROM debian@sha256:" + "a" * 64 +
        "\nRUN useradd --uid 10001 --gid 10001 uibc\nUSER uibc\n",
        encoding="utf-8")
    for name in ("base-image.pin", "node.pin", "verify-env.pins"):
        (tmp_path / "docker" / name).write_text(name + "\n", encoding="utf-8")
    (tmp_path / "uibc_core" / "core.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "outsider_rerun.py").write_text("# steps\n", encoding="utf-8")
    return tmp_path


def _record(root):
    fp, files = ce.fingerprint(str(root))
    return {
        "schema": "uibc-container-run/v1",
        "commit": "0" * 40,
        "run": {"id": "1", "job": "container-check", "url": "https://example/1"},
        "image": {"id": "sha256:" + "b" * 64,
                  "base_pin_sha256": ce._sha256_file(str(root / "docker" / "base-image.pin")),
                  "node_pin_sha256": ce._sha256_file(str(root / "docker" / "node.pin")),
                  "env_pins_sha256": ce._sha256_file(str(root / "docker" / "verify-env.pins"))},
        "container": {"uid": "10001", "user": "uibc"},
        "steps": {k: "PASS" for k in ce.STEPS},
        "second_impl": "VERDICT: TREE OK",
        "log_sha256": "c" * 64,
        "fingerprint": fp,
        "fingerprint_files": files,
    }


def test_a_good_record_has_no_problems(tmp_path):
    root = _tree(tmp_path)
    assert ce.record_problems(str(root), _record(root)) == []


def test_changing_a_covered_file_makes_the_record_describe_another_tree(tmp_path):
    root = _tree(tmp_path)
    rec = _record(root)
    (root / "uibc_core" / "core.py").write_text("x = 2\n", encoding="utf-8")
    problems = ce.record_problems(str(root), rec)
    assert any("another tree" in p for p in problems), problems


def test_moving_a_pin_is_caught_even_if_the_fingerprint_was_recomputed(tmp_path):
    """A record rebuilt by the thing being measured must still be refused."""
    root = _tree(tmp_path)
    rec = _record(root)
    (root / "docker" / "base-image.pin").write_text("other\n", encoding="utf-8")
    rec["fingerprint"], _ = ce.fingerprint(str(root))
    problems = ce.record_problems(str(root), rec)
    assert any("base-image.pin changed" in p for p in problems), problems


def test_a_record_that_disagrees_with_the_dockerfile_user_is_refused(tmp_path):
    root = _tree(tmp_path)
    rec = _record(root)
    rec["container"]["uid"] = "0"
    problems = ce.record_problems(str(root), rec)
    assert any("uid 0" in p for p in problems), problems


def test_a_record_that_invents_a_user_name_is_refused(tmp_path):
    root = _tree(tmp_path)
    rec = _record(root)
    rec["container"]["user"] = "root"
    problems = ce.record_problems(str(root), rec)
    assert any("says user" in p for p in problems), problems


def test_the_uid_in_useradd_is_checked_not_just_the_name(tmp_path):
    root = _tree(tmp_path)
    rec = _record(root)
    rec["container"]["uid"] = "10002"
    problems = ce.record_problems(str(root), rec)
    assert any("creates" in p for p in problems), problems


def test_a_failed_step_cannot_be_recorded_as_a_pass(tmp_path):
    root = _tree(tmp_path)
    rec = _record(root)
    rec["steps"]["tests"] = "FAIL"
    problems = ce.record_problems(str(root), rec)
    assert any("step tests" in p for p in problems), problems


def test_a_record_with_no_run_to_look_at_is_an_assertion(tmp_path):
    root = _tree(tmp_path)
    rec = _record(root)
    rec["run"]["url"] = ""
    problems = ce.record_problems(str(root), rec)
    assert any("run.url" in p for p in problems), problems


def test_probe_without_a_record_says_the_tree_cannot_say(tmp_path):
    root = _tree(tmp_path)
    probe = ce.probe(str(root), lambda p, d=None: d)
    assert probe["recorded"] is False
    assert "cannot say so" in probe["reason"]


def test_probe_accepts_the_shipped_record_shape(tmp_path):
    root = _tree(tmp_path)
    rec = _record(root)
    (root / "governance" / "docker" / "container-run.json").write_text(
        json.dumps(rec), encoding="utf-8")
    probe = ce.probe(str(root), lambda p, d=None: json.load(open(p, encoding="utf-8")))
    assert probe["recorded"] and probe["valid"], probe
    assert "quoted, not verified" in probe["reason"]


def test_bytecode_written_by_a_test_run_does_not_move_the_fingerprint(tmp_path):
    # The first record matched 160 files on the runner and 158 in a clean
    # checkout, because uibc_core/__pycache__ had been written in between.
    root = _tree(tmp_path)
    before = ce.fingerprint(str(root))
    cache = root / "uibc_core" / "__pycache__"
    cache.mkdir()
    (cache / "engine.cpython-313.pyc").write_bytes(b"not a real module")
    after = ce.fingerprint(str(root))
    assert after == before, (before, after)
