"""Reconcile identity fields inside each decision package.

The decision manifest points each gate case at a package directory by `pkg`
(`cases/<id>/pkg`). The package membership audit confirms the directory
carries its identity record, lifecycle log, manifest, evidence index, and seal,
but it does not check that those members agree on who the package belongs to.
The package manifest could name one agent, the identity record another, and the
lifecycle events a third, while the directory still looks complete and the
decision/exit pairing still passes.

This module joins the three identity-bearing members of a decision package:

* ``manifest.json``: ``agent_id``, ``agent_version``;
* ``identity.json``: ``agent_id``, ``version``;
* ``lifecycle.json``: each event's ``agent_id``.

It checks:

* the manifest and identity record agree on the agent id;
* the lifecycle events carry that same agent id;
* the manifest and identity record agree on the agent version.

It does not verify the identity record against the seal, recompute digests,
re-run the gate, or decide the verdict; those remain seal, digest, runner,
replay, and verdict audits.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "compare", "summary"]

SUITE_REL = pathlib.Path("conformance/decisions")


def _read(pkg_dir: pathlib.Path, name: str) -> dict | None:
    f = pkg_dir / name
    if not f.is_file():
        return None
    return json.loads(f.read_text(encoding="utf-8"))


def compare(cases: list[dict], suite: pathlib.Path) -> tuple[str, list[Check]]:
    agent_mismatch: list[str] = []
    version_mismatch: list[str] = []

    for case in cases:
        cid = str(case.get("id", ""))
        pkg = str(case.get("pkg", ""))
        pkg_dir = suite / pkg

        manifest = _read(pkg_dir, "manifest.json")
        identity = _read(pkg_dir, "identity.json")
        lifecycle = _read(pkg_dir, "lifecycle.json")

        if manifest is None or identity is None:
            agent_mismatch.append("%s:manifest/identity unreadable" % cid)
            continue

        mid = manifest.get("agent_id")
        iid = identity.get("agent_id")
        version = manifest.get("agent_version")
        iversion = identity.get("version")

        if mid != iid:
            agent_mismatch.append("%s:manifest=%r identity=%r" % (cid, mid, iid))

        if lifecycle is not None:
            for idx, event in enumerate(lifecycle.get("events", [])):
                if event.get("agent_id") != iid:
                    agent_mismatch.append(
                        "%s:lifecycle[%d]=%r identity=%r" % (cid, idx,
                                                             event.get("agent_id"), iid))

        if version != iversion:
            version_mismatch.append("%s:manifest=%r identity=%r" % (cid, version, iversion))

    checks = [
        Check("identity:agent-id-aligned", PASS if not agent_mismatch else FAIL,
              "manifest, identity record, and lifecycle events name one agent%s" % (
                  "; " + "; ".join(agent_mismatch[:6]) if agent_mismatch else "")),
        Check("identity:version-aligned", PASS if not version_mismatch else FAIL,
              "manifest and identity record agree on the agent version%s" % (
                  "; " + "; ".join(version_mismatch[:6]) if version_mismatch else "")),
    ]

    verdict = BLOCKED if (agent_mismatch or version_mismatch) else READY
    return verdict, checks


def audit(root: pathlib.Path, manifest: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    suite = root / SUITE_REL
    try:
        if manifest is None:
            manifest = json.loads((suite / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]
    return compare(manifest.get("cases", []), suite)


def summary(root: pathlib.Path) -> str:
    manifest = json.loads((root / SUITE_REL / "manifest.json").read_text(encoding="utf-8"))
    cases = manifest.get("cases", [])
    verdict, _ = audit(root, manifest)
    return json.dumps({"cases": len(cases), "verdict": verdict}, sort_keys=True)
