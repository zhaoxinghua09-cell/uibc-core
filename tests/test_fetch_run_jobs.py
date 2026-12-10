"""The fetch tool, checked without a network.

Round 82 turned a three-round hand ritual into `tools/fetch_run_jobs.py`. The tests below
use an injected opener, so the interesting questions - what headers went out, what happens
on a 403, whether a failed fetch leaves a file behind - are answerable on a machine with
no token and no route to GitHub.

The one that matters most: **a failed fetch must not write a file**. An empty or partial
file under a run's name is the exact shape of "evidence" that looks fine to a sidecar and
is not an answer at all.
"""

import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import fetch_run_jobs  # noqa: E402


def _opener(status, body=b"", seen=None):
    def open_(url, headers):
        if seen is not None:
            seen.append((url, dict(headers)))
        return status, body
    return open_


def test_the_two_endpoints_are_the_two_urls_rounds_kept_retyping():
    jobs = fetch_run_jobs.url_for("UIBC/uibc-core", "48442137080", "jobs")
    run = fetch_run_jobs.url_for("UIBC/uibc-core", "48442137080", "run")
    assert jobs == ("https://api.github.com/repos/UIBC/uibc-core/actions/runs/"
                    "48442137080/jobs?per_page=40")
    assert run == ("https://api.github.com/repos/UIBC/uibc-core/actions/runs/48442137080")
    assert "/jobs" not in run, "the run endpoint must not be the job table"


def test_the_token_comes_from_the_environment_and_an_empty_one_is_no_token():
    assert fetch_run_jobs.token_from_env({"GITHUB_TOKEN": "x", "GH_TOKEN": "y"}) == "x"
    assert fetch_run_jobs.token_from_env({"GITHUB_TOKEN": "  ", "GH_TOKEN": "y"}) == "y"
    assert fetch_run_jobs.token_from_env({"GITHUB_TOKEN": ""}) is None
    assert fetch_run_jobs.token_from_env({}) is None


def test_with_a_token_the_request_carries_it_and_without_one_it_does_not():
    seen = []
    fetch_run_jobs.fetch("https://api.github.com/x", "tok", opener=_opener(200, b"{}", seen))
    assert seen[0][1]["Authorization"] == "Bearer tok"
    seen.clear()
    fetch_run_jobs.fetch("https://api.github.com/x", None, opener=_opener(200, b"{}", seen))
    assert "Authorization" not in seen[0][1], (
        "an anonymous request must not pretend to be authenticated")


def test_a_403_says_what_github_said_and_whether_a_token_was_used():
    body = json.dumps({"message": "API rate limit exceeded for 101.47.175.200."}).encode()
    try:
        fetch_run_jobs.fetch("https://api.github.com/x", None, opener=_opener(403, body))
    except fetch_run_jobs.FetchError as exc:
        assert exc.status == 403
        assert "API rate limit exceeded for 101.47.175.200." in exc.message
        assert "no token at all" in exc.message
    else:
        raise AssertionError("a 403 was reported as an answer")


def test_a_bad_token_is_not_reported_as_a_rate_limit():
    body = json.dumps({"message": "Bad credentials"}).encode()
    try:
        fetch_run_jobs.fetch("https://api.github.com/x", "stale", opener=_opener(401, body))
    except fetch_run_jobs.FetchError as exc:
        assert exc.status == 401
        assert "Bad credentials" in exc.message
        assert "carried a token" in exc.message
    else:
        raise AssertionError("a 401 was reported as an answer")


def test_a_failed_fetch_leaves_no_file_behind(tmp_path, monkeypatch):
    body = json.dumps({"message": "API rate limit exceeded."}).encode()
    monkeypatch.setattr(fetch_run_jobs, "_opener_default", _opener(403, body))
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    code = fetch_run_jobs.main(["48442137080"])
    assert code == 3
    assert list(tmp_path.iterdir()) == [], (
        "a failed fetch wrote something - an empty file under a run's name is worse than "
        "no file, because a sidecar can be pointed at it")


def test_a_good_fetch_writes_the_bytes_it_hashed(tmp_path, monkeypatch, capsys):
    payload = b'{"total_count": 1, "jobs": []}'
    monkeypatch.setattr(fetch_run_jobs, "_opener_default", _opener(200, payload))
    monkeypatch.setattr(fetch_run_jobs, "token_from_env", lambda environ=None: None)
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "jobs.json"
    assert fetch_run_jobs.main(["48442137080", "--out", str(out), "--json"]) == 0
    assert out.read_bytes() == payload
    summary = json.loads(capsys.readouterr().out)
    assert summary["sha256"] == hashlib.sha256(payload).hexdigest()
    assert summary["bytes"] == len(payload)
    assert summary["endpoint"] == "jobs"
    assert summary["token"] == "none (anonymous)", summary["token"]


def test_a_non_numeric_run_id_is_a_usage_error_not_a_url():
    assert fetch_run_jobs.main(["48442137080/../../x"]) == 2
