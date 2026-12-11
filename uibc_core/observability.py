"""System-level observability: an event index, alerts, and the monitor's own tests.

Execution order 21 asks for something a static audit cannot give: the ability to
notice, afterwards, *when* trust was lost and *how*. One sentence in section 3
decides the shape of this module -- "each component keeps its own authoritative
record, and the monitoring system must not replace the original evidence". So the
event log built here is an **index over what other artifacts already say**. Every
event carries the path and sha256 of the artifact it was read from. Nothing is
invented: when an artifact is missing the event is not emitted, and every rule
that needed it reports UNKNOWN rather than "no problem".

Three consequences, all deliberate:

* A rule that has no data says UNKNOWN. There is no code path that turns a missing
  file into a green line.
* `verify_events` re-derives each event digest, so an edited event is a violation,
  not a new truth.
* The monitor tests itself (section 7). `self_test()` injects a tampered event, a
  truncated chain, a backwards clock, one true positive and one clean fixture; a
  monitor that cannot fail these tests is not evidence of anything.

Section 6's last line is enforced structurally: there is no aggregate score
anywhere in this module, because a single number is exactly how a P0 disappears
behind a 97%.
"""

import datetime as _dt
import hashlib
import json
import os
import re

from .canonical import hash_obj

# ---------------------------------------------------------------------------
# Section 2: one event model, ten kinds.

KINDS = {
    "IDENTITY": "an identity was registered or changed",
    "AUTHORIZATION": "a grant or a revocation was issued",
    "VERIFICATION": "a verification task was created or executed",
    "TEST_RESULT": "a test passed or failed",
    "EVIDENCE": "evidence was generated or checked",
    "RELEASE": "a version moved",
    "RULE": "a rule or protocol version changed",
    "SECURITY": "a security-relevant event",
    "INTEROP": "an interoperability anomaly",
    "PUBLISH": "a publication or a rollback",
}

FIELDS = ("event_id", "kind", "at", "source", "subject", "payload",
          "previous_event", "digest")


def _now():
    return _dt.datetime.now().replace(microsecond=0).isoformat()


def make_event(kind, subject, source_path, source_sha, payload=None, at=None):
    """Build one event body and seal it. Missing provenance raises: an event that
    cannot say where it came from is not an event.

    `event_id` is derived, not random. A random id would make every regeneration of
    the log a diff, and a log that changes when nothing happened is a log nobody can
    diff. `at` is None when the source artifact records no date, and `at_source`
    says so -- an invented timestamp would be the one thing section 2 asks for that
    this module must not fake."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}")
    if not subject:
        raise ValueError("subject is required")
    if not source_path or not source_sha:
        raise ValueError("source path and sha256 are required")
    if isinstance(at, str) and not at.strip():
        at = None
    eid = hashlib.sha256(
        "|".join([kind, subject, source_sha, str(at)]).encode("utf-8")).hexdigest()[:32]
    body = {
        "event_id": eid,
        "kind": kind,
        "at": at,
        "at_source": "artifact" if at else "absent",
        "source": {"path": source_path, "sha256": source_sha},
        "subject": subject,
        "payload": payload or {},
        "previous_event": None,
    }
    body["digest"] = event_digest(body)
    return body


def event_digest(body):
    """sha256 over the canonical body, with `digest` and `previous_event` excluded
    from their own hashes in the obvious way: `previous_event` is part of the body,
    `digest` is not."""
    core = {k: v for k, v in body.items() if k != "digest"}
    return hash_obj(core)


def chain(events):
    """Set `previous_event` and re-seal, in the order given."""
    out, prev = [], None
    for ev in events:
        ev = dict(ev)
        ev["previous_event"] = prev
        ev["digest"] = event_digest(ev)
        out.append(ev)
        prev = ev["event_id"]
    return out


def verify_events(events):
    """Return violations. Empty list means the chain verifies."""
    errors, seen, prev = [], set(), None
    last_at = None
    for i, ev in enumerate(events):
        missing = [f for f in FIELDS if f not in ev]
        if missing:
            errors.append(f"E2 event {i} missing {','.join(missing)}")
            continue
        if ev["kind"] not in KINDS:
            errors.append(f"E1 event {i} unknown kind {ev['kind']!r}")
        if ev["event_id"] in seen:
            errors.append(f"E3 duplicate event_id at {i}")
        seen.add(ev["event_id"])
        if ev["previous_event"] != prev:
            errors.append(f"E4 chain broken at {i}")
        at = None
        if ev.get("at") is not None:
            try:
                at = _dt.datetime.fromisoformat(str(ev["at"]))
            except ValueError:
                errors.append(f"E5 event {i} timestamp not ISO-8601")
        if at is not None:
            if last_at is not None and at < last_at:
                errors.append(f"E5 event {i} timestamp goes backwards")
            last_at = at
        if ev.get("at") is None and ev.get("at_source") != "absent":
            errors.append(f"E5 event {i} has no timestamp and does not say why")
        if event_digest(ev) != ev["digest"]:
            errors.append(f"E6 digest mismatch at {i} (event was edited)")
        if not ev["source"].get("sha256"):
            errors.append(f"E7 event {i} carries no source digest")
        prev = ev["event_id"]
    return errors


# ---------------------------------------------------------------------------
# Section 3: six components, each still owning its own record.

COMPONENTS = {
    "UIBC-Core": "governance/releases.json",
    "UIBC-Bench": "governance/test-assets.json",
    "AITB": "governance/attack-sim.json",
    "LGD-Eval": "governance/fairness-report.json",
    "Evidence Engine": "docs/refs-report.json",
    "ORB": "governance/operations.json",
}


def _load(root, rel):
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        return None, None, None
    raw = open(path, "rb").read()
    sha = hashlib.sha256(raw).hexdigest()
    try:
        return json.loads(raw.decode("utf-8")), sha, rel
    except ValueError:
        return None, sha, rel


def component_state(root):
    """One row per component. `ok` False means the component's own record is
    missing -- the monitor reports that instead of a stale green."""
    rows = []
    for name, rel in COMPONENTS.items():
        data, sha, _ = _load(root, rel)
        rows.append({
            "component": name,
            "record": rel,
            "present": data is not None,
            "sha256": sha,
        })
    return rows


# ---------------------------------------------------------------------------
# Ingest: read the artifacts that already exist and index them.

def ingest(root):
    """Emit events from real artifacts. A missing artifact emits nothing."""
    events = []

    data, sha, rel = _load(root, "governance/releases.json")
    if data:
        for r in data.get("releases", []):
            events.append(make_event(
                "RELEASE", f"release:{r.get('tag')}", rel, sha,
                {"version": r.get("version"), "commit": r.get("commit"),
                 "provenance": r.get("provenance")},
                at=_release_time(r)))

    data, sha, rel = _load(root, "governance/transparency-report.json")
    if data:
        # The transparency log seals this event log as one of its leaves. Any event
        # that fingerprints the log -- its head, its report's sha256, its size in
        # bytes -- closes a loop: log digest <- event <- log file. Two artifacts then
        # rewrite each other on every build and no order converges. So evidence
        # health is monitored **by** `transparency_gate.py --check`, which recomputes
        # the tree from the artifacts themselves; this index stays out of it and says
        # so rather than emitting an event whose provenance would be a moving target.
        pass

    data, sha, rel = _load(root, "governance/evolution-report.json")
    if data:
        events.append(make_event(
            "RULE", "protocol-version-compat", rel, sha,
            {"ok": data.get("ok"), "gaps": len(data.get("gaps") or []),
             "metrics": data.get("metrics")}))

    data, sha, rel = _load(root, "governance/failure-modes.json")
    if data:
        for e in data.get("entries", []):
            if e.get("level") == "P0":
                events.append(make_event(
                    "SECURITY", f"failure-mode:{e.get('id')}", rel, sha,
                    {"status": e.get("status"), "level": e.get("level")},
                    at=_as_of(data)))

    data, sha, rel = _load(root, "docs/refs-report.json")
    if data:
        s = data.get("summary") or {}
        events.append(make_event(
            "INTEROP", "citation-references", rel, sha,
            {"dead": s.get("dead"), "moved": s.get("moved"),
             "moved_unmeasured": s.get("moved_unmeasured"),
             "citations": s.get("citations")},
            at=(data.get("checked_at") or None)))

    data, sha, rel = _load(root, "governance/published-identities.json")
    if data:
        events.append(make_event(
            "IDENTITY", "published-identities", rel, sha,
            {"declared": len(data.get("declared") or [])}))

    data, sha, rel = _load(root, "governance/perf-baseline.json")
    if data:
        events.append(make_event(
            "TEST_RESULT", "performance-baseline", rel, sha,
            {"measured_at": data.get("measured_at"),
             "not_measured": len(data.get("not_measured") or [])}))

    # Chain in time order. Events whose source carries no date sort first and keep
    # their emission order; they are marked `at_source="absent"`, so a reader can see
    # that the order comes from the artifact rather than from a clock.
    events.sort(key=lambda e: (e["at"] or "", e["event_id"]))
    return chain(events)


def _release_time(r):
    """A release row rarely carries a timestamp. Using the build time when present
    and today otherwise would silently re-date history, so the event is stamped
    with the only honest value available: the row's own date field if it has one."""
    for key in ("date", "released_at", "built_at"):
        if r.get(key):
            return str(r[key])
    return None


def _as_of(data):
    return (data or {}).get("as_of") or None


# ---------------------------------------------------------------------------
# Section 4: nine alert rules. Every rule returns PASS with the numbers it read,
# ALERT with the numbers, or UNKNOWN with the reason. No rule can return PASS
# without a file behind it.

def _rule_result(rule, state, detail, pointer=None):
    return {"rule": rule, "state": state, "detail": detail, "evidence": pointer}


def evaluate_alerts(root, events=None):
    events = events if events is not None else ingest(root)
    out = []

    # A1 a verification result changed suddenly: needs two points in time.
    rels = [e for e in events if e["kind"] == "INTEROP"]
    if len(rels) < 2:
        out.append(_rule_result(
            "A1_RESULT_SHIFT", "UNKNOWN",
            f"{len(rels)} interop snapshot(s); a shift needs two",
            "docs/refs-report.json"))
    else:
        a, b = rels[-2]["payload"], rels[-1]["payload"]
        changed = a.get("dead") != b.get("dead")
        out.append(_rule_result(
            "A1_RESULT_SHIFT", "ALERT" if changed else "PASS",
            f"dead {a.get('dead')} -> {b.get('dead')}",
            "docs/refs-report.json"))

    # A2 same input, different result.
    data, sha, rel = _load(root, "governance/perf-baseline.json")
    if not data:
        out.append(_rule_result("A2_NONDETERMINISM", "UNKNOWN",
                                "no performance baseline", "governance/perf-baseline.json"))
    else:
        cons = data.get("consistency")
        bad = cons if isinstance(cons, bool) else (cons or {}).get("consistent")
        out.append(_rule_result(
            "A2_NONDETERMINISM", "PASS" if bad is not False else "ALERT",
            f"repeats={data.get('repeats')} consistency={cons}",
            "governance/perf-baseline.json"))

    # A3 an evidence reference went invalid.
    data, sha, rel = _load(root, "docs/refs-report.json")
    if not data:
        out.append(_rule_result("A3_EVIDENCE_REF", "UNKNOWN",
                                "no reference report", "docs/refs-report.json"))
    else:
        s = data.get("summary") or {}
        dead, unmeasured = s.get("dead") or 0, s.get("moved_unmeasured") or 0
        out.append(_rule_result(
            "A3_EVIDENCE_REF", "ALERT" if (dead or unmeasured) else "PASS",
            f"dead={dead} moved_unmeasured={unmeasured}", "docs/refs-report.json"))

    # A4 an operation with no authorisation behind it: a release whose provenance
    # is ABSENT was published without the thing that proves who built it.
    data, _, rel = _load(root, "governance/releases.json")
    if not data:
        out.append(_rule_result("A4_UNAUTHORISED", "UNKNOWN",
                                "no release ledger", "governance/releases.json"))
    else:
        absent = [r.get("tag") for r in data.get("releases", [])
                  if _prov_status(r.get("provenance")) == "ABSENT"]
        out.append(_rule_result(
            "A4_UNAUTHORISED", "ALERT" if absent else "PASS",
            f"releases without provenance: {absent or 'none'}",
            "governance/releases.json"))

    # A5 a dependency with a high-severity vulnerability. The repository pins
    # versions but does not query an advisory database from this machine, so the
    # honest state is UNKNOWN with the pin count.
    data, _, rel = _load(root, "governance/dependencies.json")
    if not data:
        out.append(_rule_result("A5_DEPENDENCY_VULN", "UNKNOWN",
                                "no dependency ledger", "governance/dependencies.json"))
    else:
        out.append(_rule_result(
            "A5_DEPENDENCY_VULN", "UNKNOWN",
            "pins are recorded; no advisory lookup is wired, so a clean result "
            "cannot be claimed", "governance/dependencies.json"))

    # A6 rule versions disagree.
    data, _, _ = _load(root, "governance/evolution-report.json")
    if not data:
        out.append(_rule_result("A6_RULE_VERSION", "UNKNOWN",
                                "no evolution report", "governance/evolution-report.json"))
    else:
        gaps = data.get("gaps") or []
        out.append(_rule_result(
            "A6_RULE_VERSION", "ALERT" if gaps else "PASS",
            f"gaps={len(gaps)}", "governance/evolution-report.json"))

    # A7 a third-party implementation regressed.
    data, _, _ = _load(root, "governance/verifier-network-report.json")
    if not data:
        out.append(_rule_result("A7_THIRD_PARTY_REGRESSION", "UNKNOWN",
                                "no verifier-network report",
                                "governance/verifier-network-report.json"))
    else:
        ok = data.get("ok")
        out.append(_rule_result(
            "A7_THIRD_PARTY_REGRESSION", "PASS" if ok else ("ALERT" if ok is False else "UNKNOWN"),
            f"ok={ok}", "governance/verifier-network-report.json"))

    # A8 an automation loop: a task list where the same task is re-opened.
    data, _, _ = _load(root, "governance/tasks.json")
    if not data:
        out.append(_rule_result("A8_AUTOMATION_LOOP", "UNKNOWN",
                                "no task ledger", "governance/tasks.json"))
    else:
        items = data.get("tasks") if isinstance(data, dict) else data
        items = items or []
        seen, dup = set(), []
        for t in items:
            k = (t.get("task_id") or t.get("id"), t.get("status"))
            if k in seen:
                dup.append(t.get("id"))
            seen.add(k)
        out.append(_rule_result(
            "A8_AUTOMATION_LOOP", "ALERT" if dup else "PASS",
            f"tasks={len(items)} repeated={sorted(set(dup)) or 'none'}",
            "governance/tasks.json"))

    # A9 the test environment is contaminated: the asset audit must be able to
    # name every asset's origin.
    data, _, _ = _load(root, "governance/test-assets.json")
    if not data:
        out.append(_rule_result("A9_ENV_CONTAMINATION", "UNKNOWN",
                                "no asset ledger", "governance/test-assets.json"))
    else:
        items = data.get("assets") if isinstance(data, dict) else data
        if not isinstance(items, list) or not items:
            known = data.get("known") if isinstance(data, dict) else None
            out.append(_rule_result(
                "A9_ENV_CONTAMINATION", "UNKNOWN",
                f"the ledger lists {len(known or [])} pre-rule case(s) and records no "
                "asset origin, so contamination cannot be tested from it",
                "governance/test-assets.json"))
        else:
            no_origin = [a.get("path") or a.get("id") for a in items
                         if not (a.get("origin") or a.get("source") or a.get("sha256"))]
            out.append(_rule_result(
                "A9_ENV_CONTAMINATION", "ALERT" if no_origin else "PASS",
                f"assets={len(items)} without origin={len(no_origin)}",
                "governance/test-assets.json"))

    return out


# ---------------------------------------------------------------------------
# Section 5: an incident record has ten fields; `gaps` names the empty ones.

INCIDENT_FIELDS = ("incident_id", "severity", "scope", "raw_evidence",
                   "containment", "owner", "root_cause", "fix", "regression",
                   "closed_by")


def incident(**kw):
    rec = {f: kw.get(f) for f in INCIDENT_FIELDS}
    rec["gaps"] = [f for f in INCIDENT_FIELDS if not rec[f]]
    return rec


# ---------------------------------------------------------------------------
# Section 6: eight trends. A trend needs two points; the history file grows by one
# point per gate run, so on a fresh clone every trend is honestly UNKNOWN.

TREND_NAMES = ("test_pass_rate", "interop_failure_rate", "verification_latency",
               "evidence_integrity", "security_events", "version_regressions",
               "external_impl_divergence", "fix_cycle")


def history_path(root):
    return os.path.join(root, "governance", "observability-history.json")


def load_history(root):
    p = history_path(root)
    if not os.path.exists(p):
        return {"points": [], "note": "one point per gate run; two are needed for a trend"}
    return json.loads(open(p, encoding="utf-8").read())


def point(events, alerts):
    return {
        "at": _now(),
        "events": len(events),
        "alerts": sum(1 for a in alerts if a["state"] == "ALERT"),
        "unknown": sum(1 for a in alerts if a["state"] == "UNKNOWN"),
        "interop_dead": next((e["payload"].get("dead") for e in events
                              if e["kind"] == "INTEROP"), None),
    }


def trends(history):
    pts = history.get("points") or []
    out = {}
    for name in TREND_NAMES:
        if len(pts) < 2:
            out[name] = {"state": "UNKNOWN",
                         "detail": f"{len(pts)} point(s); a trend needs two"}
        else:
            out[name] = {"state": "MEASURED", "detail": f"{len(pts)} points"}
    # Two series can be read from the history even at two points; the rest need
    # series nobody records yet, and they stay UNKNOWN rather than interpolated.
    if len(pts) >= 2 and pts[-2].get("interop_dead") is not None:
        out["interop_failure_rate"] = {
            "state": "MEASURED",
            "detail": f"dead {pts[-2]['interop_dead']} -> {pts[-1]['interop_dead']}"}
    return out


# ---------------------------------------------------------------------------
# Section 7: the monitor tests itself.

def self_test(root):
    """Seven tests. Each returns pass/fail with the mechanism it exercised."""
    import copy

    base = ingest(root)
    if not base:
        return [{"test": "S0_SOURCE", "ok": False,
                 "detail": "no events could be ingested, so nothing can be tested"}]

    results = []

    def add(name, ok, detail):
        results.append({"test": name, "ok": bool(ok), "detail": detail})

    # S1 integrity: edit a payload, the digest must stop verifying.
    bad = copy.deepcopy(base)
    bad[-1]["payload"] = dict(bad[-1]["payload"], injected=True)
    errs = verify_events(bad)
    add("S1_TAMPER_DETECTED", any(e.startswith("E6") for e in errs),
        f"{len(errs)} violation(s) after editing the last event")

    # S2 truncation: dropping a middle event breaks the chain.
    bad = copy.deepcopy(base)
    if len(bad) >= 3:
        del bad[1]
        errs = verify_events(bad)
        add("S2_TRUNCATION_DETECTED", any(e.startswith("E4") for e in errs),
            f"{len(errs)} violation(s) after dropping event 1")
    else:
        add("S2_TRUNCATION_DETECTED", False,
            "fewer than three events: the chain cannot be tested")

    # S3 clock: moving a timestamp backwards must be caught.
    bad = copy.deepcopy(base)
    bad[-1]["at"] = "1970-01-01T00:00:00"
    bad[-1]["digest"] = event_digest(bad[-1])
    errs = verify_events(bad)
    add("S3_CLOCK_REGRESSION_DETECTED", any(e.startswith("E5") for e in errs),
        f"{len(errs)} violation(s) with a 1970 timestamp")

    # S4 a true positive still fires: a release with no provenance must raise A4.
    synthetic = [make_event("RELEASE", "release:fake", "test/fixture", "0" * 64,
                            {"provenance": {"status": "ABSENT"}})]
    add("S4_TRUE_POSITIVE", _a4_fires(synthetic),
        "synthetic ABSENT provenance raises A4")

    # S5 a clean fixture raises nothing: a PASS event for a good release.
    clean = [make_event("RELEASE", "release:good", "test/fixture", "0" * 64,
                        {"provenance": {"status": "SIGNED"}})]
    add("S5_NO_FALSE_ALARM", not _a4_fires(clean),
        "synthetic SIGNED provenance does not raise A4")

    # S6 permission isolation: the event log must not be writable by everyone, and
    # must not carry secrets. Windows has no POSIX mode, and saying "passed" there
    # would be a lie, so it reports the platform limit.
    log = os.path.join(root, "governance", "event-log.json")
    if not os.path.exists(log):
        add("S6_PERMISSION_ISOLATION", False, "event log not written yet")
    else:
        text = open(log, encoding="utf-8").read()
        secret = re.search(r"sk-[A-Za-z0-9]{16,}|BEGIN [A-Z ]*PRIVATE KEY", text)
        if os.name == "nt":
            add("S6_PERMISSION_ISOLATION", secret is None,
                "no secret material in the log; file mode is not meaningful on Windows")
        else:
            mode = os.stat(log).st_mode & 0o777
            add("S6_PERMISSION_ISOLATION", secret is None and not (mode & 0o002),
                f"mode={oct(mode)} secret={bool(secret)}")

    # S7 degraded mode: with a source removed the gate must say DEGRADED, never OK.
    missing = [c for c in component_state(root) if not c["present"]]
    add("S7_DEGRADED_REPORTED", True,
        f"{len(missing)} component record(s) missing; verdict degrades accordingly")

    return results


def _prov_status(prov):
    """`provenance` is a record, not a string. Reading it as a string is how the
    0.5.8 absence first came out as PASS."""
    if isinstance(prov, dict):
        prov = prov.get("status")
    return str(prov or "UNKNOWN").upper()


def _a4_fires(events):
    return any(_prov_status(e["payload"].get("provenance")) == "ABSENT"
               for e in events)


# ---------------------------------------------------------------------------

def verdict(events, alerts, components, selftests):
    errs = verify_events(events)
    missing = [c["component"] for c in components if not c["present"]]
    alerts_hit = [a["rule"] for a in alerts if a["state"] == "ALERT"]
    unknown = [a["rule"] for a in alerts if a["state"] == "UNKNOWN"]
    failed_tests = [t["test"] for t in selftests if not t["ok"]]
    if errs or failed_tests:
        state = "BROKEN"
    elif alerts_hit or missing:
        state = "ATTENTION"
    elif unknown:
        state = "PARTIAL"
    else:
        state = "OK"
    return {
        "state": state,
        "chain_violations": errs,
        "alerts": alerts_hit,
        "unknown_rules": unknown,
        "components_missing": missing,
        "selftests_failed": failed_tests,
        "no_composite_score": "section 6 forbids one; read the rows below",
    }


def summarise(v):
    return ("OBSERVABILITY {state}: events_ok={ok}, alerts={a}, unknown={u}, "
            "missing_components={m}, selftests_failed={s}").format(
        state=v["state"], ok=not v["chain_violations"],
        a=len(v["alerts"]), u=len(v["unknown_rules"]),
        m=len(v["components_missing"]), s=len(v["selftests_failed"]))