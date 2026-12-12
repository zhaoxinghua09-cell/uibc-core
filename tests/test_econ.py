"""Order 25's gate, tested the way the order asks to be judged: by what refuses.

The interesting tests here are not the ones that read the tree. They are the
ones that take a passing tree, change one thing that a policy document would
have promised, and require the gate to notice.
"""

import datetime
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from uibc_core import econ  # noqa: E402

GATE = os.path.join(ROOT, "tools", "econ_gate.py")


def run(*args, cwd=ROOT):
    return subprocess.run([sys.executable, GATE, *args], cwd=cwd,
                          capture_output=True, text=True)


def minimal_tree(tmp_path):
    """A tree that satisfies every criterion the gate can reach, to be broken."""
    root = tmp_path
    (root / "uibc_core").mkdir()
    (root / "docs").mkdir()
    (root / "governance" / "econ").mkdir(parents=True)
    (root / ".github").mkdir()

    (root / "LICENSE").write_text("Apache License\nVersion 2.0\n", encoding="utf-8")
    (root / "LICENSE-TEXT").write_text("Creative Commons Attribution 4.0\n",
                                       encoding="utf-8")
    for name in ("verify.py", "chain.py", "canonical.py", "cli.py"):
        (root / "uibc_core" / name).write_text("# no network, no money\n",
                                               encoding="utf-8")
    for path in ("docs/SPEC-PROPOSAL-v0.1.md", "vectors/a.json", "tests/t.txt",
                 "SECURITY.md", "INTEROP-REGISTRY.md", "CONTRIBUTING.md",
                 "docs/SECOND-IMPLEMENTATION.md", "ROLES.md", "paper/paper.md",
                 "governance/pilots.json", "docs/COMPETITOR-GATE-PARITY.md",
                 "governance/conflicts.json", "TRADEMARK.md", "SUCCESSION.md",
                 "docs/ECOSYSTEM.md"):
        p = root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        if path.endswith(".json"):
            p.write_text('{"maintainers": [{"name": "x"}]}', encoding="utf-8")
        else:
            p.write_text("# x\n", encoding="utf-8")
    (root / "TRADEMARK.md").write_text(
        "Nominative use is allowed; this licence does not grant the marks.\n",
        encoding="utf-8")
    (root / "SUCCESSION.md").write_text(
        "| Successor | Yes — named |\n\nBus factor: 2.\n", encoding="utf-8")
    (root / "pyproject.toml").write_text(
        '[project]\nname = "x"\ndependencies = []\n', encoding="utf-8")
    (root / ".github" / "CODEOWNERS").write_text("* @someone\n", encoding="utf-8")
    (root / "governance" / "econ" / "contributors.json").write_text(json.dumps({
        "as_of": "2026-12-11",
        "people": [{"name": "a", "affiliation": "official", "role": "maintainer",
                    "commits": 9},
                   {"name": "b", "affiliation": "external", "role": "contributor",
                    "commits": 1}]}), encoding="utf-8")
    (root / "governance" / "econ" / "funding.json").write_text(
        '{"records": []}', encoding="utf-8")
    econ.dump_json(str(root / "governance" / "econ" / "license-lock.json"), {
        "locks": [
            {"file": "LICENSE", "spdx": "Apache-2.0",
             "sha256": econ.sha256_file(str(root / "LICENSE"))},
            {"file": "LICENSE-TEXT", "spdx": "CC BY 4.0",
             "sha256": econ.sha256_file(str(root / "LICENSE-TEXT"))},
        ],
        "history": [],
    })
    return str(root)


def states(report):
    return {c["id"]: c["state"] for c in report["criteria"]}


# --- the public core --------------------------------------------------------


def test_the_six_public_core_items_are_where_the_order_puts_them():
    rows = econ.public_core_report(ROOT)
    assert len(rows) == 6
    assert all(r["present"] for r in rows), [r["path"] for r in rows if not r["present"]]


def test_the_licenses_are_read_from_the_files_not_asserted():
    lic = econ.license_facts(ROOT)
    assert lic["code"]["spdx"] == "Apache-2.0"
    assert lic["text"]["spdx"] == "CC BY 4.0"
    assert len(lic["code"]["sha256"]) == 64


def test_a_missing_core_item_is_a_problem_named_by_path(tmp_path):
    root = minimal_tree(tmp_path)
    os.remove(os.path.join(root, "SECURITY.md"))
    bad = econ.core_problems(econ.public_core_report(root), econ.license_facts(root))
    assert any("SECURITY.md" in b for b in bad)


def test_a_relabelled_license_is_caught_not_trusted(tmp_path):
    root = minimal_tree(tmp_path)
    with open(os.path.join(root, "LICENSE"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Business Source License\n")
    bad = econ.core_problems(econ.public_core_report(root), econ.license_facts(root))
    assert any("Apache-2.0" in b for b in bad)


# --- verification cannot be bought -----------------------------------------


def test_the_verdict_path_carries_no_payment_vocabulary_and_no_network_import():
    scan = econ.paywall_scan(ROOT)
    assert scan["modules_scanned"] >= 3
    assert scan["hits"] == []


def test_a_planted_payment_hook_is_found(tmp_path):
    root = minimal_tree(tmp_path)
    p = os.path.join(root, "uibc_core", "verify.py")
    with open(p, "a", encoding="utf-8", newline="\n") as fh:
        fh.write("def _gate(account):\n    return account.subscription_active\n")
    assert "verify.py: subscription" in econ.paywall_scan(root)["hits"]


def test_a_planted_network_import_in_a_verdict_module_is_found(tmp_path):
    root = minimal_tree(tmp_path)
    p = os.path.join(root, "uibc_core", "chain.py")
    with open(p, "a", encoding="utf-8", newline="\n") as fh:
        fh.write("import urllib.request\n")
    assert "chain.py: import urllib" in econ.paywall_scan(root)["hits"]


def test_the_word_entitlement_is_not_mistaken_for_a_price():
    # A delegation chain's entitlement is authority, not money. If the scan ever
    # grows this token back, this test is the reason it should not.
    assert "entitlement" not in econ.PAYWALL_TOKENS


def test_the_package_declares_no_runtime_dependency():
    deps = econ.dependency_declaration(ROOT)
    assert deps["present"] is True
    assert deps["runtime_deps"] == []


# --- channels, rules, assets ------------------------------------------------


def test_all_eight_channels_name_a_file_that_exists():
    rows = econ.channel_report(ROOT)
    assert len(rows) == 8
    assert all(r["present"] for r in rows), [r["entry"] for r in rows if not r["present"]]


def test_a_channel_with_no_entry_point_is_reported_missing(tmp_path):
    root = minimal_tree(tmp_path)
    os.remove(os.path.join(root, "ROLES.md"))
    rows = econ.channel_report(root)
    assert [r["id"] for r in rows if not r["present"]] == ["community-maintenance"]


def test_six_fair_rules_and_every_met_one_names_its_evidence():
    """A rule may be MET only when a check backs it, and the note has to say which.

    Until this round four rules were answered by prose. The paid-certificate rule
    and the hidden-failure rule now have scans; the test therefore stops asking
    "which rules are allowed to be MET" and asks the durable question instead:
    if it is MET, point at the evidence in one line.
    """
    report = econ.acceptance(ROOT)
    assert len(report["fair"]) == 6
    for row in report["fair"]:
        if row["state"] == "MET":
            assert row["note"], row
            assert any(key in row["note"] for key in
                       ("scanned", "workflow", "parity", "conflicts", "sender",
                        "hit(s)")), row


def test_the_deeper_codeowners_pattern_wins():
    rules = [("*", ["@root"]), ("docs", ["@docs"]), ("docs/spec", ["@spec"])]
    assert econ.owner_for("docs/spec/x.md", rules) == ["@spec"]
    assert econ.owner_for("docs/other.md", rules) == ["@docs"]
    assert econ.owner_for("tools/x.py", rules) == ["@root"]


def test_every_asset_class_has_an_owner_here():
    report = econ.acceptance(ROOT)
    assert [a["kind"] for a in report["assets"]]
    if not os.path.exists(os.path.join(ROOT, ".github", "CODEOWNERS")):
        pytest.skip("CODEOWNERS is a property of the repository, not of the archive")
    assert all(a["owners"] for a in report["assets"] if a["present"])


# --- the license lock -------------------------------------------------------


def test_the_published_licenses_match_their_locks():
    report = econ.acceptance(ROOT)
    assert report["license_problems"] == []


def test_an_edited_license_without_a_recorded_relock_fails_the_gate(tmp_path):
    root = minimal_tree(tmp_path)
    assert run("--root", root).returncode == 0
    with open(os.path.join(root, "LICENSE"), "a", encoding="utf-8",
              newline="\n") as fh:
        fh.write("\nAdditional restriction: none.\n")
    out = run("--root", root, "--check")
    assert out.returncode == 2
    assert "ECON STALE" in out.stdout


def test_relock_refuses_an_empty_reason(tmp_path):
    root = minimal_tree(tmp_path)
    out = run("--root", root, "--relock")
    assert out.returncode == 2
    assert "why" in out.stdout


def test_relock_records_why_and_clears_the_finding(tmp_path):
    root = minimal_tree(tmp_path)
    with open(os.path.join(root, "LICENSE"), "a", encoding="utf-8",
              newline="\n") as fh:
        fh.write("\nAdditional restriction: none.\n")
    assert econ.license_check(root, econ.license_facts(root),
                              econ.license_lock(root))
    out = run("--root", root, "--relock", "--why",
              "the project moved to a stricter license on purpose")
    assert out.returncode == 0
    assert "changed: LICENSE" in out.stdout
    assert econ.license_check(root, econ.license_facts(root),
                              econ.license_lock(root)) == []


# --- metrics that must not be rounded up -----------------------------------


def test_nine_metrics_and_none_of_them_silently_zero_for_missing_data():
    report = econ.acceptance(ROOT)
    assert len(report["metrics"]) == 9
    by_id = {m["id"]: m for m in report["metrics"]}
    # Issue handling moved from UNKNOWN to a dated snapshot; it may still read
    # UNKNOWN (no snapshot, or one older than 180 days), but it must never be a
    # silent 0 with no source behind it.
    issue = by_id["issue-handling-efficiency"]
    assert issue["state"] in ("UNKNOWN", "MEASURED"), issue
    if issue["state"] == "UNKNOWN":
        assert issue["value"] is None, issue
    else:
        assert "snapshot" in issue["source"], issue
    # Revenue is allowed to be DECLARED (a file we signed) but never MEASURED:
    # a declaration is not an audit, and the state has to say which one it is.
    revenue = by_id["commercial-support-of-core"]
    assert revenue["state"] in ("UNKNOWN", "DECLARED"), revenue
    if revenue["state"] == "DECLARED":
        assert "not an audit" in revenue["source"], revenue
        assert "audited=false" in revenue["source"], revenue
    else:
        assert revenue["value"] is None, revenue
    fund = by_id["funding-transparency"]
    assert fund["state"] in ("NONE", "DECLARED"), fund
    if fund["state"] == "DECLARED":
        assert "not an audit" in fund["source"], fund
        assert "audited=false" in fund["source"], fund
    else:
        assert fund["value"] == 0, fund
    # The participation count is the one that must never be typed in: it is
    # MEASURED only through rows whose receipts are re-hashed.
    part = by_id["external-participants"]
    assert part["state"] in ("MEASURED", "UNKNOWN"), part
    assert "re-hashed" in part["source"], part


def test_the_contributor_ledger_says_one_person_and_no_outsider():
    report = econ.acceptance(ROOT)
    by_id = {m["id"]: m for m in report["metrics"]}
    assert by_id["unofficial-contributor-share"]["value"] == 0
    assert by_id["independent-maintainers"]["value"] == 1
    assert by_id["maintenance-concentration"]["value"] >= 90


def test_an_external_contributor_in_the_ledger_changes_the_share(tmp_path):
    root = minimal_tree(tmp_path)
    report = econ.acceptance(root)
    by_id = {m["id"]: m for m in report["metrics"]}
    # one official and one external person in that ledger: half the people are
    # outside, which is the number the order asks for, not a count of commits.
    assert by_id["unofficial-contributor-share"]["value"] == 50


# --- the two that cannot be argued upward ----------------------------------


def test_one_entity_and_no_outside_participation_are_not_met():
    st = states(econ.acceptance(ROOT))
    assert st["SINGLE_ENTITY_CONTINUITY"] == "NOT_MET"
    assert st["INDEPENDENT_PARTICIPATION"] == "NOT_MET"


def test_the_report_carries_all_eleven_criteria():
    report = econ.acceptance(ROOT)
    assert len(report["criteria"]) == 11
    ids = {c["id"] for c in report["criteria"]}
    assert {"NO_PAYWALL_VERIFICATION", "LICENSE_LOCKED",
            "EXIT_AND_SUCCESSION"} <= ids


def test_the_page_counts_its_own_metric_states():
    """A sentence that names how many metrics are UNKNOWN must be computed.

    The acceptance total was hard-coded once ("4 of 6" while the criteria summed
    to 7) and the metrics sentence was hard-coded the same way ("two UNKNOWN and
    one NONE"). Both are the same defect: a number that cannot follow its own
    data. This test recomputes from the report and looks for that number.
    """
    report = econ.acceptance(ROOT)
    with open(os.path.join(ROOT, "docs", "ECOSYSTEM.md"), encoding="utf-8") as fh:
        page = fh.read()
    n_measured = sum(1 for m in report["metrics"] if m["state"] == "MEASURED")
    assert "%d of these carry a number from a committed source" % n_measured in page
    for state in ("NONE", "DECLARED", "UNKNOWN"):
        n = sum(1 for m in report["metrics"] if m["state"] == state)
        assert "%d are %s" % (n, state) in page, (state, n)
    assert "Two of these are UNKNOWN" not in page


# --- the gate itself --------------------------------------------------------


def test_the_gate_builds_and_then_checks_clean(tmp_path):
    root = minimal_tree(tmp_path)
    assert run("--root", root).returncode == 0
    out = run("--root", root, "--check")
    assert out.returncode == 0, out.stdout
    assert "ECON" in out.stdout


def test_a_changed_criterion_makes_the_tree_stale(tmp_path):
    root = minimal_tree(tmp_path)
    assert run("--root", root).returncode == 0
    os.remove(os.path.join(root, "TRADEMARK.md"))
    out = run("--root", root, "--check")
    assert out.returncode == 2
    assert "STALE" in out.stdout


def test_require_ok_refuses_while_a_criterion_is_open(tmp_path):
    root = minimal_tree(tmp_path)
    out = run("--root", root, "--require-ok")
    assert out.returncode == 2
    assert "ECON OPEN" in out.stdout


def test_the_shipped_page_says_what_it_cannot_claim():
    text = open(os.path.join(ROOT, "docs", "ECOSYSTEM.md"), encoding="utf-8").read()
    assert "What this page cannot claim" in text
    assert "0 external" in text or "0 patches" in text
    assert "UNKNOWN" in text


def test_the_module_reads_no_git_and_no_network():
    src = open(os.path.join(ROOT, "uibc_core", "econ.py"), encoding="utf-8").read()
    imports = [ln.strip() for ln in src.splitlines()
               if ln.strip().startswith(("import ", "from "))]
    for line in imports:
        for bad in ("subprocess", "urllib", "socket", "requests", "http", "ssl"):
            assert bad not in line, line


@pytest.mark.parametrize("key", ["met", "partial", "not_met", "criteria"])
def test_the_counts_add_up(key):
    report = econ.acceptance(ROOT)
    c = report["counts"]
    assert c["met"] + c["partial"] + c["not_met"] == c["criteria"]
    assert key in c
    assert econ.summary(report).startswith("ECON ")

def _snapshot(tmp, as_of, total=13, answered=0, open_=8, oldest=17.4):
    import json as _json
    d = os.path.join(tmp, "governance", "econ")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "issues.json"), "w", encoding="utf-8") as fh:
        _json.dump({"as_of": as_of, "issues_total": total,
                    "issues_with_a_response": answered, "issues_open": open_,
                    "oldest_open_issue_days": oldest}, fh)


def test_issue_metric_says_unknown_when_no_one_took_a_snapshot(tmp_path):
    m = econ.issue_metric(str(tmp_path))
    assert m["state"] == "UNKNOWN", m
    assert "issue_stats.py" in m["source"], m


def test_issue_metric_reports_coverage_not_a_median_from_nothing(tmp_path):
    """On 2026-12-12 the real snapshot had 13 issues and 0 answers.

    A median latency computed from zero samples would be a number the page could
    display and no reader could check. Coverage is what the data supports.
    """
    today = datetime.date.today().isoformat()
    _snapshot(str(tmp_path), today)
    m = econ.issue_metric(str(tmp_path))
    assert m["state"] == "MEASURED", m
    assert m["value"] == 0, m
    assert "13" in m["source"] and today in m["source"], m
    assert "median latency is null" in m["source"], m


def test_an_old_snapshot_stops_being_a_measurement(tmp_path):
    """A number nobody refreshed is history; past 180 days it reads UNKNOWN."""
    old = (datetime.date.today() - datetime.timedelta(days=200)).isoformat()
    _snapshot(str(tmp_path), old)
    m = econ.issue_metric(str(tmp_path))
    assert m["state"] == "UNKNOWN", m
    assert "200 days" in m["source"] or "180" in m["source"], m


# --- fair competition: the checks that were prose until this round ---------


def _wf(tmp, name, body):
    d = os.path.join(tmp, ".github", "workflows")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
        fh.write(body)


def test_a_swallow_nobody_watches_fails_the_gate(tmp_path):
    """`continue-on-error` is allowed only when a named step observes the outcome."""
    _wf(str(tmp_path), "ci.yml",
        "jobs:\n  a:\n    steps:\n"
        "      - name: Do the thing\n"
        "        continue-on-error: true\n"
        "        run: false\n")
    out = econ.hidden_failure_scan(str(tmp_path))
    assert any(p.startswith("H1 ") for p in out["problems"]), out


def test_a_swallow_whose_observer_was_deleted_fails_the_gate(tmp_path):
    """An allowlist entry is a promise that someone is watching. Break it and fail."""
    _wf(str(tmp_path), "ci.yml",
        "jobs:\n  a:\n    steps:\n"
        "      - name: Do the thing\n"
        "        continue-on-error: true\n"
        "        run: false\n")
    d = os.path.join(str(tmp_path), "governance", "econ")
    os.makedirs(d)
    with open(os.path.join(d, "swallow-allowlist.json"), "w", encoding="utf-8") as fh:
        json.dump({"entries": [{"file": "ci.yml", "step": "Do the thing",
                                "compensated_by": "A step that no longer exists"}]}, fh)
    out = econ.hidden_failure_scan(str(tmp_path))
    assert any(p.startswith("H5 ") for p in out["problems"]), out


def test_an_allowlist_entry_that_no_longer_swallows_fails_the_gate(tmp_path):
    """The other direction: an allowlist that only grows is a place to hide."""
    _wf(str(tmp_path), "ci.yml",
        "jobs:\n  a:\n    steps:\n      - name: Do the thing\n        run: true\n")
    d = os.path.join(str(tmp_path), "governance", "econ")
    os.makedirs(d)
    with open(os.path.join(d, "swallow-allowlist.json"), "w", encoding="utf-8") as fh:
        json.dump({"entries": [{"file": "ci.yml", "step": "Do the thing",
                                "compensated_by": "Do the thing"}]}, fh)
    out = econ.hidden_failure_scan(str(tmp_path))
    assert any(p.startswith("H6 ") for p in out["problems"]), out


def test_or_true_outside_a_comment_is_flagged(tmp_path):
    _wf(str(tmp_path), "ci.yml",
        "jobs:\n  a:\n    steps:\n      - name: Do the thing\n"
        "        run: |\n          pytest || true\n")
    out = econ.hidden_failure_scan(str(tmp_path))
    assert any(p.startswith("H2 ") for p in out["problems"]), out


def test_a_priced_certificate_in_a_document_is_flagged(tmp_path):
    """The point of the scan: an offer would have to appear as one."""
    with open(os.path.join(str(tmp_path), "PRICING.md"), "w", encoding="utf-8") as fh:
        fh.write("A conformance certificate fee is 500 USD per year.\n")
    out = econ.paid_certificate_scan(str(tmp_path))
    assert out["hits"], out
    assert out["hits"][0]["file"] == "PRICING.md"


def test_saying_we_do_not_gate_on_payment_is_not_an_offer(tmp_path):
    """The first version of this scan flagged our own policy sentence.

    A scanner that reports the sentence "we do not gate on payment" as a payment
    gate teaches the next person to delete the sentence, not the gate.
    """
    with open(os.path.join(str(tmp_path), "POLICY.md"), "w", encoding="utf-8") as fh:
        fh.write("We do not gate verification on payment, and the ISO text is "
                 "paywalled, so we cite the public summary.\n")
    out = econ.paid_certificate_scan(str(tmp_path))
    assert out["hits"] == [], out
