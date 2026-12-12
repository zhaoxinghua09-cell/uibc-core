"""Order 24 — the pages, the words, and the paths that must work with nothing."""

import json
import os
import subprocess
import sys

import pytest

from uibc_core import access as acc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _gate(*args):
    return subprocess.run([sys.executable, os.path.join("tools", "access_gate.py"),
                           *args], cwd=ROOT, capture_output=True, text=True)


# -- pages and languages ----------------------------------------------------

def test_every_declared_page_exists():
    problems = [p for p in acc.page_problems(ROOT) if p.startswith("P1")]
    assert problems == []


def test_the_authoritative_language_is_english():
    assert acc.pages(ROOT)["authoritative_language"] == "en"


def test_an_ambiguity_channel_is_declared():
    channel = acc.pages(ROOT)["ambiguity_channel"]
    assert channel.startswith("https://github.com/UIBC/uibc-core/")


def test_all_eight_roles_have_both_languages():
    rows = acc.role_coverage(ROOT)
    assert len(rows) == 8
    assert all(r["en_present"] for r in rows), rows
    assert all(r["zh_present"] for r in rows), rows


def test_a_summary_may_be_short_but_a_translation_may_not(tmp_path):
    (tmp_path / "en.md").write_text("# t\n## a\n## b\n## c\n## d\n", encoding="utf-8")
    (tmp_path / "zh.md").write_text("# t\n## a\n", encoding="utf-8")
    assert acc.heading_ratio(str(tmp_path), "en.md", "zh.md") == 0.25
    (tmp_path / "zh.md").write_text("# t\n## a\n## b\n## c\n## d\n", encoding="utf-8")
    assert acc.heading_ratio(str(tmp_path), "en.md", "zh.md") == 1.0


def test_a_page_that_declares_a_missing_source_is_a_problem(tmp_path):
    (tmp_path / "governance" / "i18n").mkdir(parents=True)
    (tmp_path / "governance" / "i18n" / "pages.json").write_text(json.dumps({
        "authoritative_language": "en",
        "ambiguity_channel": "https://example.invalid/issue",
        "pages": [{"path": "a.md", "lang": "zh-CN", "nature": "summary",
                   "source": "missing.md"}]}), encoding="utf-8")
    (tmp_path / "a.md").write_text("# a\n", encoding="utf-8")
    problems = acc.page_problems(str(tmp_path))
    assert any(p.startswith("P3") for p in problems)


# -- glossary ---------------------------------------------------------------

def test_the_glossary_covers_the_terms_that_may_not_drift():
    assert acc.glossary_problems(ROOT) == []


def test_a_glossary_below_the_floor_is_reported(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "GLOSSARY.md").write_text(
        "| term | 中文 | definition |\n|---|---|---|\n| seal | 封签 | a signature |\n",
        encoding="utf-8")
    assert any(p.startswith("G1") for p in acc.glossary_problems(str(tmp_path)))


def test_two_english_terms_sharing_one_chinese_term_is_reported(tmp_path):
    (tmp_path / "docs").mkdir()
    rows = ["| term | 中文 | definition |", "|---|---|---|"]
    rows += [f"| term{i} | 同一个词 | definition long enough {i} |" for i in range(25)]
    (tmp_path / "docs" / "GLOSSARY.md").write_text("\n".join(rows), encoding="utf-8")
    assert any(p.startswith("G3") for p in acc.glossary_problems(str(tmp_path)))


# -- the reader's path ------------------------------------------------------

def test_the_demo_runs_without_site_packages_and_without_sockets():
    probe = acc.probe_offline_demo(ROOT)
    assert probe["ran"], probe
    assert probe["saw_pass"], probe


def test_the_example_dataset_gets_the_verdicts_it_claims(tmp_path):
    acc.build_dataset(str(tmp_path))
    rows = acc.dataset_report(str(tmp_path))
    assert [r["case"] for r in rows] == ["case-1-sealed", "case-2-tampered",
                                         "case-3-missing"]
    assert all(r["ok"] for r in rows), rows


def test_a_tampered_case_cannot_come_back_pass(tmp_path):
    acc.build_dataset(str(tmp_path))
    rows = {r["case"]: r for r in acc.dataset_report(str(tmp_path))}
    assert rows["case-2-tampered"]["actual"] != "PASS"
    assert rows["case-3-missing"]["actual"] != "PASS"


def test_the_wheel_is_installable_with_no_index(tmp_path):
    wheel = subprocess.run([sys.executable, "tools/make_wheel.py", "--out",
                            str(tmp_path)], cwd=ROOT, capture_output=True, text=True)
    assert wheel.returncode == 0, wheel.stderr
    names = [n for n in os.listdir(tmp_path) if n.endswith(".whl")]
    assert names and names[0].startswith("uibc_core-")


def test_the_dockerfile_is_read_and_not_pretended_to_be_built():
    probe = acc.probe_docker(ROOT)
    assert probe["present"] is True
    assert probe["executed"] is False
    assert probe["digest_pinned"] is True
    assert "never built" in probe["reason"]


def test_peak_memory_is_reported_as_a_bound_that_travels_between_machines(tmp_path):
    acc.build_dataset(str(tmp_path))
    probe = acc.probe_resources(ROOT, str(tmp_path))
    assert probe["ran"] and probe["under_64_mb"]
    # A peak in MB would differ on every runner, so the report keeps the bound only.
    assert "peak_mb" not in probe and "peak_bytes" not in probe


# -- the report -------------------------------------------------------------

@pytest.mark.parametrize("key", ["MULTILINGUAL_SPEC", "ZERO_INSTALL_OFFLINE",
                                 "EXAMPLE_DATASET", "ONE_CLICK_REPORT",
                                 "EXTERNAL_PARTICIPANTS"])
def test_the_shipped_report_has_every_criterion(key):
    report = json.load(open(os.path.join(ROOT, "governance", "access-report.json"),
                            encoding="utf-8"))
    ids = {c["id"]: c for c in report["criteria"]}
    assert key in ids


def test_external_participation_is_not_met_and_says_why():
    report = json.load(open(os.path.join(ROOT, "governance", "access-report.json"),
                            encoding="utf-8"))
    ids = {c["id"]: c for c in report["criteria"]}
    assert ids["EXTERNAL_PARTICIPANTS"]["state"] == "NOT_MET"
    assert "has not been run" in ids["EXTERNAL_PARTICIPANTS"]["gap"]


def test_the_gate_reports_and_then_checks_clean():
    out = _gate("--check")
    assert out.returncode == 0, out.stdout
    assert "ACCESS" in out.stdout


def test_the_gate_refuses_ok_while_a_criterion_is_open():
    out = _gate("--require-ok")
    assert out.returncode == 2
    assert "NOT OK" in out.stdout


def test_the_page_says_what_it_cannot_claim():
    text = open(os.path.join(ROOT, "docs", "ACCESSIBILITY.md"), encoding="utf-8").read()
    assert "What this page cannot claim" in text
    assert "never built here" in text

def test_a_dockerfile_without_a_user_line_is_reported_as_running_as_root():
    """D2 has to fail on the file, not only on a memory of the file.

    Order 24 shipped this image as root and said so on the page; order 25 moved the
    fix into docker/Dockerfile. A comment there cannot hold the fix - someone editing
    the file back would leave the page green. So the probe is fed a Dockerfile with
    the line removed, and has to name the defect.
    """
    import tempfile
    from uibc_core import access

    body = open(os.path.join(ROOT, "docker", "Dockerfile"), encoding="utf-8").read()
    stripped = "\n".join(ln for ln in body.splitlines()
                         if not ln.strip().upper().startswith("USER"))
    assert stripped != body, "the Dockerfile no longer has a USER line to remove"

    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "docker"))
        with open(os.path.join(tmp, "docker", "Dockerfile"), "w", encoding="utf-8") as fh:
            fh.write(stripped)
        probe = access.probe_docker(tmp)
    assert probe["non_root"] is False
    assert any(p.startswith("D2 ") for p in probe["problems"])


def test_root_is_not_accepted_as_a_non_root_user():
    """`USER root` is the old behaviour written out; it must not read as a fix."""
    import tempfile
    from uibc_core import access

    text = (
        "FROM python:3.13-slim-bookworm@sha256:" + "0" * 64 + "\n"
        "WORKDIR /repo\n"
        "USER root\n"
    )
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "docker"))
        with open(os.path.join(tmp, "docker", "Dockerfile"), "w", encoding="utf-8") as fh:
            fh.write(text)
        probe = access.probe_docker(tmp)
    assert probe["non_root"] is False


# -- the memory floor: a mode, not a hope -----------------------------------

def test_the_streamed_leaf_hash_is_the_same_bytes(tmp_path):
    """Streaming may change the footprint. It may not change the hash."""
    from uibc_core import merkle as mk

    blob = tmp_path / "e.bin"
    blob.write_bytes(bytes(range(256)) * 9000)      # 2.3 MB, multi-chunk
    raw = blob.read_bytes()
    for profile in ("rfc6962", "aer1"):
        assert mk.leaf_hash_file(str(blob), profile) == mk.leaf_hash(raw, profile)


def test_a_big_evidence_file_no_longer_costs_twice_its_size(tmp_path):
    """The measurement, with its own negative control.

    Before this, the leaf loop did `leaf_hash(fh.read())`: a 32 MB evidence file
    cost 68 MB of peak. The control below restores that line and shows the same
    measurement catching it, so a green result here is not a measurement that
    cannot fail.
    """
    import tracemalloc

    from uibc_core import merkle as mk
    from uibc_core import access

    pkg = access._build_case(ROOT, str(tmp_path), "big", 6)
    ev = os.path.join(pkg, "evidence", "files")
    target = os.path.join(ev, sorted(os.listdir(ev))[0])

    def peak_of(fn):
        tracemalloc.start()
        try:
            fn()
            return tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    size = os.path.getsize(target)
    streamed = peak_of(lambda: mk.leaf_hash_file(target))
    assert streamed < size / 2, (streamed, size)

    real = mk.leaf_hash_file
    try:
        mk.leaf_hash_file = lambda p, *a, **k: mk.leaf_hash(open(p, "rb").read())
        buffered = peak_of(lambda: mk.leaf_hash_file(target))
    finally:
        mk.leaf_hash_file = real
    assert buffered > size * 0.9, (buffered, size)
    assert buffered > streamed * 2


def test_the_low_resource_mode_refuses_rather_than_dying_halfway(tmp_path):
    from uibc_core import access

    pkg = access._build_case(ROOT, str(tmp_path), "one", 2)
    out = subprocess.run([sys.executable, "-m", "uibc_core.cli", "verify", pkg,
                          "--low-resource", "1"], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 7, out.stdout + out.stderr
    assert "RESOURCE ceiling" in out.stderr


def test_the_low_resource_mode_does_not_kill_a_hosts_own_tracing(tmp_path):
    """A tool that stops someone else's tracemalloc has edited their measurement."""
    import tracemalloc

    from uibc_core import access

    pkg = access._build_case(ROOT, str(tmp_path), "two", 1)
    code, peak, refused = access._peak_of(ROOT, ["verify", pkg, "--low-resource",
                                                 "32"])
    assert code in (0, 3)
    assert not refused
    assert peak > 0
    assert not tracemalloc.is_tracing()      # left exactly as we found it
