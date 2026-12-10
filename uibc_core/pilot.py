"""Trials, production pilots and release operations (order 20, v29).

Order 20 asks for three things we did not have a shape for:

* a trial is a real person trying UIBC on a real job, and it has to record the
  job, the deployment, the problems and the outcome -- all five, or it is not
  a record;
* a pilot is a deployment with nine facts attached (order 20 section 3). Eight
  of nine is not a pilot, and a test environment passing says nothing about
  production;
* every release owes seven answers (order 20 section 8): who maintains it, for
  how long, how a security report is handled, whether there is an SLA, how to
  migrate, how to restore, and how it will be retired.

Nothing here decides that a trial happened. It refuses to store a trial that is
missing its facts, and it refuses to call something a pilot while any of the
nine is blank.
"""
from __future__ import annotations

import datetime

TRIAL_KINDS = (
    "agent_team",
    "mcp_tool_developer",
    "ai_enterprise_app",
    "security_assessor",
    "university",
)

TRIAL_FIELDS = ("kind", "scenario", "deployment", "problems", "result")

PILOT_FIELDS = (
    "scenario",
    "deployment_record",
    "version_and_config",
    "risk_assessment",
    "permission_boundary",
    "test_and_run_log",
    "incident_record",
    "user_feedback",
    "exit_and_erasure",
)

OPERATIONS_FIELDS = (
    "maintainer",
    "support_window",
    "security_response",
    "sla",
    "migration_note",
    "backup_and_restore",
    "end_of_life_notice",
)

NO_PILOT = "NO_PILOT"
PILOT_INCOMPLETE = "PILOT_INCOMPLETE"
PILOT_READY = "PILOT_READY"


def today():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def gaps(fields, entry):
    return [f for f in fields if not entry.get(f)]


def trial(kind, scenario, deployment, problems, result, who="", record=""):
    if kind not in TRIAL_KINDS:
        raise ValueError("unknown trial kind: %s" % kind)
    entry = {"kind": kind, "scenario": scenario, "deployment": deployment,
             "problems": problems, "result": result, "who": who, "record": record}
    missing = gaps(TRIAL_FIELDS, entry)
    if missing:
        raise ValueError("trial is missing: %s" % ", ".join(missing))
    entry["recorded"] = today()
    return entry


def pilot(name, **fields):
    entry = {"name": name}
    entry.update(fields)
    entry["gaps"] = gaps(PILOT_FIELDS, entry)
    entry["complete"] = not entry["gaps"]
    entry["recorded"] = today()
    return entry


def operations(version, **fields):
    entry = {"version": version}
    entry.update(fields)
    entry["gaps"] = gaps(OPERATIONS_FIELDS, entry)
    entry["complete"] = not entry["gaps"]
    return entry


def verdict(pilots):
    """A pilot is only a pilot when all nine facts are on it."""
    if not pilots:
        return {"state": NO_PILOT, "complete": 0, "incomplete": 0,
                "reasons": ["no production pilot is recorded"]}
    incomplete = [p["name"] for p in pilots if gaps(PILOT_FIELDS, p)]
    if incomplete:
        return {"state": PILOT_INCOMPLETE, "complete": 0, "incomplete": len(incomplete),
                "reasons": ["missing facts: %s" % ", ".join(incomplete)]}
    return {"state": PILOT_READY, "complete": len(pilots), "incomplete": 0, "reasons": []}


def summarise(trials, pilots, releases):
    v = verdict(pilots)
    ops = [r for r in releases.values() if r.get("complete")]
    return ("PILOT %s: trials=%d pilots=%d complete=%d operations_answers=%d/%d"
            % (v["state"], len(trials), len(pilots), v["complete"],
               len(ops), len(releases)))


def independence(trials):
    """How many trials were run by somebody who is not the maintainer."""
    return sum(1 for t in trials if (t.get("who") or "").lower() not in ("", "maintainer"))