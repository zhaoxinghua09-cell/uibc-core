"""Cross-generation compatibility (order 17, v25).

The order asks for one thing that can actually be checked: that the core does
not become a dependent of one AI generation. This module is the judgement half
of that; ``tools/evolution_gate.py`` is the command, ``tools/crossgen_run.py``
is the part that really executes the seven cross-generation scenarios.

Two rules carry the weight, and both exist because the alternative is a slide
deck:

1. **A layer that only exists in prose is not a layer.** Every abstraction
   layer must point at modules that are in the tree, and at adapters that do
   not require editing the core protocol. An adapter that says
   ``touches_core: true`` is a gap, not a feature.
2. **Research is not support.** An adapter may be listed as RESEARCH forever
   without penalty. It becomes ``IMPLEMENTED_TESTED`` only with a test path
   that exists and a receipt carrying a sha256 and an independence flag.
   Order section 6 says the same thing in words; this makes it fail.

The version policy is deliberately narrow. A 0.x verifier accepts producers on
its own minor line and the one before it, and refuses anything newer. Refusing
is the correct behaviour for "new agent, old tool": silently accepting a
receipt from a protocol you do not implement is how a verifier becomes a
rubber stamp.
"""
from __future__ import annotations

import json
import os
import re

__all__ = [
    "EvolutionError", "LAYERS", "LAYER_TITLES", "ADAPTER_STATES",
    "PROTOCOL_FIELDS", "COMPAT_CLASSES", "CRYPTO_STATES", "SCENARIOS",
    "RESULTS", "version_tuple", "version_compat", "attribute",
    "layer_gaps", "adapter_gaps", "version_gaps", "crypto_gaps",
    "crossgen_gaps", "metrics", "declared_metric_mismatch", "summarise",
]

LAYERS = (
    "identity", "evidence", "behaviour", "authorization",
    "evaluation", "interop", "reporting",
)

LAYER_TITLES = {
    "identity": "身份抽象层",
    "evidence": "证据抽象层",
    "behaviour": "行为验证层",
    "authorization": "授权与治理层",
    "evaluation": "评估层",
    "interop": "互操作层",
    "reporting": "报告与审计层",
}

ADAPTER_STATES = ("RESEARCH", "IMPLEMENTED_TESTED", "RETIRED", "REJECTED")

PROTOCOL_FIELDS = (
    "diff", "compatibility", "security_impact", "migration",
    "rollback", "history_interpretation", "eol",
)

COMPAT_CLASSES = ("BACKWARD", "FORWARD", "BREAKING")

CRYPTO_STATES = ("ACTIVE", "VERIFY_ONLY", "EXPERIMENTAL", "RETIRED")

SCENARIOS = (
    "old-agent-new-verifier",
    "new-agent-old-tool",
    "mixed-protocol-versions",
    "algorithm-upgrade",
    "anchor-migration",
    "historical-report-revalidation",
    "delegation-chain-change",
)

RESULTS = ("PASS", "FAIL", "UNKNOWN")

_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class EvolutionError(ValueError):
    """A record that cannot be judged at all (as opposed to judged bad)."""


def version_tuple(text: object) -> tuple[int, int, int]:
    if not isinstance(text, str):
        raise EvolutionError("version must be a string, got %r" % (text,))
    match = _VERSION_RE.match(text.strip())
    if not match:
        raise EvolutionError("version %r is not MAJOR.MINOR.PATCH" % (text,))
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def version_compat(producer: object, verifier: object,
                   supported: list | tuple | None = None) -> str:
    """Decide what a verifier at ``verifier`` does with a ``producer`` receipt.

    Returns one of ACCEPT / REFUSE_NEWER / REFUSE_MAJOR. The default window is
    the verifier's own minor line plus the one before it; ``supported`` may
    widen it explicitly, and must name full versions, not ranges.
    """
    produced = version_tuple(producer)
    accepted = version_tuple(verifier)
    if produced[0] != accepted[0]:
        return "REFUSE_MAJOR"
    if produced > accepted:
        return "REFUSE_NEWER"
    window = {accepted[:2]}
    if accepted[1] > 0:
        window.add((accepted[0], accepted[1] - 1))
    if supported is not None:
        window = {version_tuple(item)[:2] for item in supported}
    if produced[:2] not in window:
        return "REFUSE_MAJOR"
    return "ACCEPT"


def attribute(chain: object) -> dict:
    """Who started it, who ran it, who answers for it.

    The order requires the four roles to be distinguishable. A chain that does
    not name a signer on every hop, or that names two final responsible
    parties, cannot be attributed and raises.
    """
    if not isinstance(chain, list) or not chain:
        raise EvolutionError("delegation chain must be a non-empty list")
    for index, hop in enumerate(chain):
        if not isinstance(hop, dict):
            raise EvolutionError("hop %d is not an object" % index)
        if not hop.get("signed_by"):
            raise EvolutionError("hop %d carries no signer" % index)
        if not hop.get("agent"):
            raise EvolutionError("hop %d names no agent" % index)
    responsible = [hop["agent"] for hop in chain if hop.get("accepts_responsibility")]
    if len(responsible) > 1:
        raise EvolutionError("two hops claim final responsibility: %s" % responsible)
    return {
        "initiator": chain[0]["agent"],
        "executor": chain[-1]["agent"],
        "agents": [hop["agent"] for hop in chain],
        "hops": len(chain),
        "responsible": responsible[0] if responsible else chain[-1]["agent"],
        "assumed": not responsible,
    }


def _missing(root: str, rel: str) -> bool:
    return not os.path.exists(os.path.join(root, rel))


def layer_gaps(data: object, root: str) -> list[dict]:
    gaps: list[dict] = []
    if not isinstance(data, dict):
        return [{"code": "LAYERS_NOT_AN_OBJECT", "detail": repr(type(data))}]
    layers = data.get("layers")
    if not isinstance(layers, list):
        return [{"code": "LAYERS_MISSING", "detail": "no layers array"}]
    seen = set()
    for index, layer in enumerate(layers):
        if not isinstance(layer, dict):
            gaps.append({"code": "LAYER_NOT_AN_OBJECT", "detail": str(index)})
            continue
        name = layer.get("layer")
        if name not in LAYERS:
            gaps.append({"code": "UNKNOWN_LAYER", "detail": str(name)})
            continue
        if name in seen:
            gaps.append({"code": "DUPLICATE_LAYER", "detail": name})
        seen.add(name)
        modules = layer.get("modules")
        if not isinstance(modules, list) or not modules:
            gaps.append({"code": "LAYER_HAS_NO_MODULE", "detail": name})
        else:
            for rel in modules:
                if not isinstance(rel, str) or _missing(root, rel):
                    gaps.append({"code": "LAYER_MODULE_MISSING",
                                 "detail": "%s -> %s" % (name, rel)})
        if not layer.get("separates"):
            gaps.append({"code": "LAYER_DOES_NOT_SAY_WHAT_IT_SEPARATES",
                         "detail": name})
        for adapter in layer.get("adapters") or []:
            if adapter.get("touches_core"):
                gaps.append({"code": "ADAPTER_REQUIRES_CORE_EDIT",
                             "detail": "%s -> %s" % (name, adapter.get("name"))})
    for name in LAYERS:
        if name not in seen:
            gaps.append({"code": "LAYER_ABSENT", "detail": name})
    return gaps


def adapter_gaps(data: object, root: str) -> list[dict]:
    gaps: list[dict] = []
    if not isinstance(data, dict) or not isinstance(data.get("adapters"), list):
        return [{"code": "ADAPTERS_MISSING", "detail": "no adapters array"}]
    names = set()
    for index, item in enumerate(data["adapters"]):
        if not isinstance(item, dict):
            gaps.append({"code": "ADAPTER_NOT_AN_OBJECT", "detail": str(index)})
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name:
            gaps.append({"code": "ADAPTER_UNNAMED", "detail": str(index)})
            continue
        if name in names:
            gaps.append({"code": "DUPLICATE_ADAPTER", "detail": name})
        names.add(name)
        status = item.get("status")
        if status not in ADAPTER_STATES:
            gaps.append({"code": "ADAPTER_STATUS_UNKNOWN",
                         "detail": "%s -> %r" % (name, status)})
            continue
        if status == "IMPLEMENTED_TESTED":
            test = item.get("test")
            if not isinstance(test, str) or _missing(root, test):
                gaps.append({"code": "ADAPTER_CLAIMS_SUPPORT_WITHOUT_TEST",
                             "detail": "%s -> %r" % (name, test)})
            receipt = item.get("receipt") or {}
            if not isinstance(receipt, dict) or not receipt.get("sha256"):
                gaps.append({"code": "ADAPTER_CLAIMS_SUPPORT_WITHOUT_RECEIPT",
                             "detail": name})
            elif "independent" not in receipt:
                gaps.append({"code": "ADAPTER_RECEIPT_HIDES_INDEPENDENCE",
                             "detail": name})
        if status in ("RETIRED", "REJECTED") and item.get("advertised"):
            gaps.append({"code": "RETIRED_ADAPTER_STILL_ADVERTISED",
                         "detail": name})
        if status == "RESEARCH" and item.get("advertised"):
            gaps.append({"code": "RESEARCH_ADVERTISED_AS_SUPPORT",
                         "detail": name})
        if not item.get("next_step"):
            gaps.append({"code": "ADAPTER_HAS_NO_NEXT_STEP", "detail": name})
    return gaps


def version_gaps(data: object) -> list[dict]:
    gaps: list[dict] = []
    if not isinstance(data, dict) or not isinstance(data.get("releases"), list):
        return [{"code": "RELEASES_MISSING", "detail": "no releases array"}]
    seen = set()
    previous = None
    for index, rel in enumerate(data["releases"]):
        if not isinstance(rel, dict):
            gaps.append({"code": "RELEASE_NOT_AN_OBJECT", "detail": str(index)})
            continue
        version = rel.get("version")
        try:
            parsed = version_tuple(version)
        except EvolutionError as exc:
            gaps.append({"code": "RELEASE_VERSION_BAD", "detail": str(exc)})
            continue
        if version in seen:
            gaps.append({"code": "DUPLICATE_RELEASE", "detail": version})
        seen.add(version)
        if previous is not None and parsed < previous:
            gaps.append({"code": "RELEASES_NOT_ASCENDING", "detail": version})
        previous = parsed
        for field in PROTOCOL_FIELDS:
            value = rel.get(field)
            if value in (None, "", [], {}):
                gaps.append({"code": "RELEASE_FIELD_EMPTY",
                             "detail": "%s.%s" % (version, field)})
        eol = rel.get("eol")
        if isinstance(eol, str) and not _DATE_RE.match(eol):
            gaps.append({"code": "RELEASE_EOL_NOT_A_DATE",
                         "detail": "%s -> %s" % (version, eol)})
        compat = rel.get("compatibility")
        if compat not in COMPAT_CLASSES:
            gaps.append({"code": "RELEASE_COMPAT_UNKNOWN",
                         "detail": "%s -> %r" % (version, compat)})
        if compat == "BREAKING":
            if not rel.get("migration") or not rel.get("rollback"):
                gaps.append({"code": "BREAKING_WITHOUT_WAY_BACK",
                             "detail": version})
        if rel.get("supersedes") and rel["supersedes"] not in seen:
            gaps.append({"code": "SUPERSEDES_UNKNOWN_RELEASE",
                         "detail": "%s -> %s" % (version, rel["supersedes"])})
    return gaps


def crypto_gaps(data: object) -> list[dict]:
    gaps: list[dict] = []
    if not isinstance(data, dict) or not isinstance(data.get("algorithms"), list):
        return [{"code": "ALGORITHMS_MISSING", "detail": "no algorithms array"}]
    seen = set()
    for index, alg in enumerate(data["algorithms"]):
        if not isinstance(alg, dict):
            gaps.append({"code": "ALGORITHM_NOT_AN_OBJECT", "detail": str(index)})
            continue
        name = alg.get("id")
        if not isinstance(name, str) or not name:
            gaps.append({"code": "ALGORITHM_UNNAMED", "detail": str(index)})
            continue
        if name in seen:
            gaps.append({"code": "DUPLICATE_ALGORITHM", "detail": name})
        seen.add(name)
        status = alg.get("status")
        if status not in CRYPTO_STATES:
            gaps.append({"code": "ALGORITHM_STATUS_UNKNOWN",
                         "detail": "%s -> %r" % (name, status)})
            continue
        if not alg.get("since"):
            gaps.append({"code": "ALGORITHM_WITHOUT_SINCE", "detail": name})
        if status in ("VERIFY_ONLY", "RETIRED"):
            if alg.get("historical_verification") is not True:
                gaps.append({"code": "OLD_SIGNATURES_NO_LONGER_EXPLAINED",
                             "detail": name})
        if status == "ACTIVE" and alg.get("historical_verification") is not True:
            gaps.append({"code": "ACTIVE_ALGORITHM_DROPS_HISTORY",
                         "detail": name})
        if alg.get("pq_resistant") is True and not alg.get("pq_evidence"):
            gaps.append({"code": "PQ_CLAIM_WITHOUT_EVIDENCE", "detail": name})
    return gaps


def crossgen_gaps(data: object) -> list[dict]:
    gaps: list[dict] = []
    if not isinstance(data, dict) or not isinstance(data.get("scenarios"), list):
        return [{"code": "SCENARIOS_MISSING", "detail": "no scenarios array"}]
    seen = set()
    for index, row in enumerate(data["scenarios"]):
        if not isinstance(row, dict):
            gaps.append({"code": "SCENARIO_NOT_AN_OBJECT", "detail": str(index)})
            continue
        name = row.get("scenario")
        if name not in SCENARIOS:
            gaps.append({"code": "SCENARIO_UNKNOWN", "detail": str(name)})
            continue
        if name in seen:
            gaps.append({"code": "DUPLICATE_SCENARIO", "detail": name})
        seen.add(name)
        result = row.get("result")
        if result not in RESULTS:
            gaps.append({"code": "SCENARIO_RESULT_UNKNOWN",
                         "detail": "%s -> %r" % (name, result)})
            continue
        if not row.get("detail"):
            gaps.append({"code": "SCENARIO_WITHOUT_DETAIL", "detail": name})
        if result == "PASS" and not row.get("log"):
            gaps.append({"code": "PASS_WITHOUT_LOG", "detail": name})
    for name in SCENARIOS:
        if name not in seen:
            gaps.append({"code": "SCENARIO_NOT_RUN", "detail": name})
    return gaps


def _rate(rows: list[dict], kind: str | None = None) -> dict:
    if kind is not None:
        rows = [row for row in rows if row.get("kind") == kind]
    total = len(rows)
    passed = sum(1 for row in rows if row.get("result") == "PASS")
    unknown = sum(1 for row in rows if row.get("result") == "UNKNOWN")
    return {"passed": passed, "total": total, "unknown": unknown,
            "rate": (round(passed / total, 4) if total else None)}


def metrics(data: dict) -> dict:
    """The seven indicators of order section 9, computed from the records."""
    scenarios = (data.get("crossgen") or {}).get("scenarios") or []
    adapters = (data.get("adapters") or {}).get("adapters") or []
    supported = [a for a in adapters if a.get("status") == "IMPLEMENTED_TESTED"]
    return {
        "version_compat_rate": _rate(scenarios, "compat"),
        "migration_success_rate": _rate(scenarios, "migration"),
        "historical_report_explainable_rate": _rate(scenarios, "history"),
        "adapter_coverage": {"implemented": len(supported),
                             "total": len(adapters),
                             "rate": (round(len(supported) / len(adapters), 4)
                                      if adapters else None)},
        "implemented_adapters": len(supported),
        "independent_implementations": sum(
            1 for a in supported
            if (a.get("receipt") or {}).get("independent") is True),
        "upgrade_regressions": sum(
            1 for row in scenarios
            if row.get("kind") == "upgrade" and row.get("result") == "FAIL"),
        "lts_versions": sorted(
            rel.get("version") for rel in
            ((data.get("versions") or {}).get("releases") or [])
            if rel.get("lts") is True),
    }


def declared_metric_mismatch(data: dict) -> list[dict]:
    declared = data.get("declared_metrics")
    if not isinstance(declared, dict):
        return [{"code": "METRICS_NOT_DECLARED",
                 "detail": "an undeclared metric cannot be compared"}]
    computed = metrics(data)
    gaps = []
    for key, value in declared.items():
        if key not in computed:
            gaps.append({"code": "DECLARED_METRIC_UNKNOWN", "detail": key})
        elif computed[key] != value:
            gaps.append({"code": "DECLARED_METRIC_DIFFERS",
                         "detail": "%s: declared %r, computed %r"
                                   % (key, value, computed[key])})
    return gaps


def summarise(data: dict) -> dict:
    gaps = (layer_gaps(data.get("layers"), data.get("root") or ".")
            + adapter_gaps(data.get("adapters"), data.get("root") or ".")
            + version_gaps(data.get("versions"))
            + crypto_gaps(data.get("crypto"))
            + crossgen_gaps(data.get("crossgen"))
            + declared_metric_mismatch(data))
    return {"gaps": gaps, "metrics": metrics(data), "ok": not gaps}


def load(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)