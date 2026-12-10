"""Independent verifier network and global trust governance (order 19, v27).

The order's last line is the whole design constraint: *UIBC's credibility cannot
be announced by UIBC*. So nothing here counts anything that we did ourselves as
evidence that the network exists. What this module does is decide whether a
claim about the network is allowed to be made at all:

1. **Official staff cannot be independent.** A participant whose affiliation is
   the official organisation is ``NOT_INDEPENDENT`` no matter what the record
   says. Counting nodes is not measuring independence; a hundred nodes under one
   controller is one node.
2. **A record without its raw result is a summary, not evidence.** Eight fields
   are mandatory, ``failures`` may be an empty list but must be present, and a
   conflict-of-interest declaration must exist even when it says "none".
3. **The grade cannot see who is speaking.** ``grade()`` is source-blind by
   construction, and ``source_blind()`` re-grades a record with the source
   flipped to prove it. Section 4.4 and 4.5 of the order become one function
   that fails if the property ever stops holding.
4. **A ruling before reproduction is a decision without evidence.** The seven
   dispute steps are ordered and an outcome may only be published after step 4.
5. **One subject must not hold every power.** Six powers, and holding all six
   is ``SINGLE_SUBJECT_CONTROL`` -- which is exactly the state of this project
   today, so the gate says so instead of printing a green board.
"""
from __future__ import annotations

import copy
import json
import os

__all__ = [
    "ROLES", "INDEPENDENCE", "RECORD_FIELDS", "NODE_KINDS", "NODE_FIELDS",
    "DISPUTE_STEPS", "POWERS", "METRICS", "OUTCOMES", "CAPABILITIES",
    "participant_gaps", "record_gaps", "grade", "source_blind",
    "node_gaps", "dispute_gaps", "power_gaps", "acceptance_gaps",
    "compute_metrics", "declared_metric_mismatch", "summarise",
    "split_exceptions",
]

ROLES = ("implementer", "verifier", "researcher", "governance_participant")

INDEPENDENCE = ("INDEPENDENT", "NOT_INDEPENDENT", "UNDECLARED")

# 令 §三：每项重要验证必须记录的八项。
RECORD_FIELDS = (
    "participant",        # 验证者身份
    "affiliation",        # 组织关系
    "verifier_version",   # 验证器版本
    "verifier_source",    # 代码来源
    "protocol_version",   # 被验证的协议版本
    "vectors",            # 测试向量及其版本
    "raw_result",         # 原始运行结果
    "failures",           # 失败和异常（可为空，但必须出现）
    "review",             # 复核记录
    "coi",                # 利益冲突声明（可为 "none"，但必须出现）
)

NODE_KINDS = ("individual", "university", "company", "community", "standards")

# 令 §五：节点数量不等于独立性，必须检查控制关系、代码来源、实际运行。
NODE_FIELDS = ("controller", "code_source", "last_run")

DISPUTE_STEPS = (
    "filed",              # 1 提交争议
    "evidence_registered",  # 2 登记原始证据
    "reviewer_assigned",  # 3 指定无利益冲突的复核者
    "reproduced",         # 4 独立复现
    "basis_published",    # 5 发布裁定依据
    "minority_kept",      # 6 保留少数意见
    "rules_revised",      # 7 必要时修订规则（可写 not_needed）
)

POWERS = (
    "protocol_maintenance",
    "test_rule_maintenance",
    "test_execution",
    "evidence_review",
    "release_approval",
    "dispute_adjudication",
)

METRICS = (
    "independent_implementations",
    "independent_organisations",
    "external_reproduction_rate",
    "independently_found_issues",
    "dispute_cycle_days",
    "coi_disclosure_rate",
    "official_vs_third_party_gap",
    "fixed_and_open_issues",
)

OUTCOMES = ("UPHELD", "OVERTURNED", "PARTIAL", "WITHDRAWN", "OPEN")

CAPABILITIES = ("run", "recheck", "question", "publish")


def _exists(root: str, rel) -> bool:
    if not isinstance(rel, str) or not rel.strip():
        return False
    if os.path.isabs(rel):
        return os.path.exists(rel)
    return os.path.exists(os.path.join(root or ".", rel))


def _missing(record: dict, field: str) -> bool:
    return field not in record or record[field] in (None, "")


def participant_gaps(people, official_org: str) -> list:
    """四角色、身份与组织关系；官方开发者不得自动获得独立身份（令 §二、§四.1）。

    这里判的是"宣称"：官方组织的人写 ``INDEPENDENT`` 直接判红，而不是信任
    申报字段。空列表本身不是缺口——这一轮就是空的，缺口是"标了独立却站不住"。
    """
    gaps = []
    for person in people or []:
        pid = person.get("id") or "<unnamed>"
        if person.get("role") not in ROLES:
            gaps.append({"code": "ROLE_UNKNOWN", "detail": pid})
        if _missing(person, "affiliation"):
            gaps.append({"code": "AFFILIATION_MISSING", "detail": pid})
            continue
        declared = person.get("independence", "UNDECLARED")
        if declared not in INDEPENDENCE:
            gaps.append({"code": "INDEPENDENCE_UNKNOWN", "detail": pid})
        same_org = person["affiliation"].strip().lower() == (official_org or "").strip().lower()
        if same_org and declared == "INDEPENDENT":
            gaps.append({"code": "OFFICIAL_CANNOT_BE_INDEPENDENT", "detail": pid})
    return gaps


def record_gaps(records, root: str = ".") -> list:
    """八项必填，原始结果要能打开，失败项与利益冲突必须显式出现。

    干跑（``dry_run: true``）单独一条路：它必须自己承认 ``NOT_INDEPENDENT``，
    否则就是"同操作者的自测冒充外部验证"——这也是本项目唯一真实存在的记录形态。
    """
    gaps = []
    for record in records or []:
        rid = record.get("id") or "<unnamed>"
        dry = record.get("dry_run") is True
        if dry and record.get("independence") != "NOT_INDEPENDENT":
            gaps.append({"code": "DRY_RUN_CLAIMED_INDEPENDENT", "detail": rid})
        fields = RECORD_FIELDS if not dry else tuple(
            f for f in RECORD_FIELDS if f != "review")
        for field in fields:
            if _missing(record, field):
                gaps.append({"code": "RECORD_FIELD_MISSING", "detail": f"{rid}:{field}"})
        if "failures" in record and not isinstance(record["failures"], list):
            gaps.append({"code": "FAILURES_NOT_A_LIST", "detail": rid})
        raw = record.get("raw_result")
        if isinstance(raw, str) and raw.strip():
            if not _exists(root, raw):
                gaps.append({"code": "RAW_RESULT_MISSING", "detail": f"{rid}:{raw}"})
        elif isinstance(raw, dict):
            if not raw.get("sha256"):
                gaps.append({"code": "RAW_RESULT_UNHASHED", "detail": rid})
        if not dry and record.get("review") in (None, "", []):
            gaps.append({"code": "REVIEW_MISSING", "detail": rid})
    return gaps


def grade(record: dict) -> str:
    """G0–G3，只看记录内容。

    刻意不接收 ``source``：令 §四.4/§四.5 要求官方报告不得升级、第三方报告不得
    降级。任何"看说话人"的实现都会在这里被判红（见 ``source_blind``）。
    """
    points = 0
    if record.get("raw_result"):
        points += 1
    if record.get("participant") and record.get("independence") == "INDEPENDENT":
        points += 1
    if record.get("review") not in (None, "", []):
        points += 1
    if record.get("reproduced_by") and record["reproduced_by"] != record.get("participant"):
        points += 1
    return "G%d" % min(points, 3)


def source_blind(record: dict) -> bool:
    """把 source 换成几种取值重算等级，必须完全一致。"""
    baseline = grade(record)
    for label in ("official", "third_party", "anonymous", "", None):
        probe = copy.deepcopy(record)
        probe["source"] = label
        if grade(probe) != baseline:
            return False
    return True


def node_gaps(nodes, official_org: str) -> list:
    """节点独立性：控制关系、代码来源、实际运行三者都要站得住。"""
    gaps = []
    for node in nodes or []:
        nid = node.get("id") or "<unnamed>"
        if node.get("kind") not in NODE_KINDS:
            gaps.append({"code": "NODE_KIND_UNKNOWN", "detail": nid})
        for field in NODE_FIELDS:
            if _missing(node, field):
                gaps.append({"code": "NODE_FIELD_MISSING", "detail": f"{nid}:{field}"})
        declared = node.get("independence", "UNDECLARED")
        if declared not in INDEPENDENCE:
            gaps.append({"code": "INDEPENDENCE_UNKNOWN", "detail": nid})
        controller = (node.get("controller") or "").strip().lower()
        source = (node.get("code_source") or "").strip().lower()
        official = (official_org or "").strip().lower()
        if declared == "INDEPENDENT":
            if official and controller == official:
                gaps.append({"code": "NODE_CONTROLLED_BY_OFFICIAL", "detail": nid})
            if official and source.startswith(official):
                gaps.append({"code": "NODE_RUNS_OFFICIAL_CODE", "detail": nid})
            if not _exists(".", node.get("last_run")) and not isinstance(node.get("last_run"), dict):
                gaps.append({"code": "NODE_NEVER_RAN", "detail": nid})
    return gaps


def dispute_gaps(disputes) -> list:
    """七步流程有序；没有复现就出裁定，判 ``RULING_WITHOUT_REPRODUCTION``。"""
    gaps = []
    for case in disputes or []:
        cid = case.get("id") or "<unnamed>"
        steps = case.get("steps") or {}
        # 顺序按记录里的先后（dict 保序）与令 §六 的步序比：先出现"复现"再出现
        # "提交争议"，就是流程被倒过来写，判红而不是按集合处理。
        rank = {name: index for index, name in enumerate(DISPUTE_STEPS)}
        last = -1
        for step in steps:
            if step not in rank:
                gaps.append({"code": "DISPUTE_STEP_UNKNOWN", "detail": f"{cid}:{step}"})
                continue
            if rank[step] < last:
                gaps.append({"code": "DISPUTE_STEP_OUT_OF_ORDER", "detail": f"{cid}:{step}"})
            last = rank[step]
        outcome = case.get("outcome")
        if outcome and outcome not in OUTCOMES:
            gaps.append({"code": "OUTCOME_UNKNOWN", "detail": f"{cid}:{outcome}"})
        if outcome in ("UPHELD", "OVERTURNED", "PARTIAL") and "reproduced" not in steps:
            gaps.append({"code": "RULING_WITHOUT_REPRODUCTION", "detail": cid})
        if "basis_published" in steps and "minority" not in case:
            gaps.append({"code": "MINORITY_OPINION_FIELD_MISSING", "detail": cid})
    return gaps


def power_gaps(holders: dict, official_org: str) -> list:
    """六项权力分离；一个人握全部即 ``SINGLE_SUBJECT_CONTROL``。"""
    gaps = []
    holders = holders or {}
    for power in POWERS:
        who = holders.get(power)
        if not who:
            gaps.append({"code": "POWER_UNASSIGNED", "detail": power})
    assigned = {p: holders[p] for p in POWERS if holders.get(p)}
    if len(assigned) == len(POWERS) and len(set(assigned.values())) == 1:
        gaps.append({"code": "SINGLE_SUBJECT_CONTROL",
                     "detail": next(iter(assigned.values()))})
    chair = holders.get("dispute_adjudication")
    if chair and official_org and str(chair).strip().lower() == official_org.strip().lower():
        gaps.append({"code": "ADJUDICATION_BY_OFFICIAL", "detail": str(chair)})
    return gaps


def acceptance_gaps(capabilities: dict, root: str = ".") -> list:
    """令 §九：外部组织能独立运行、复核、质疑、公开报告。四项各要一条可打开证据。"""
    gaps = []
    capabilities = capabilities or {}
    for name in CAPABILITIES:
        item = capabilities.get(name)
        if not item:
            gaps.append({"code": "CAPABILITY_MISSING", "detail": name})
            continue
        if isinstance(item, dict):
            if not item.get("evidence"):
                gaps.append({"code": "CAPABILITY_UNEVIDENCED", "detail": name})
            elif not _exists(root, item["evidence"]):
                gaps.append({"code": "CAPABILITY_EVIDENCE_MISSING",
                             "detail": f"{name}:{item['evidence']}"})
            if item.get("by_external") is not True:
                gaps.append({"code": "CAPABILITY_NOT_EXTERNAL", "detail": name})
        else:
            gaps.append({"code": "CAPABILITY_MALFORMED", "detail": name})
    return gaps


def compute_metrics(data: dict) -> dict:
    """令 §八 的八项，全部算出来；分母为 0 的一律 ``UNDEFINED``，不写 0.0。"""
    people = data.get("participants") or []
    records = data.get("records") or []
    nodes = data.get("nodes") or []
    disputes = data.get("disputes") or []
    issues = data.get("issues") or []

    independent_orgs = {p.get("affiliation") for p in people
                        if p.get("independence") == "INDEPENDENT" and p.get("affiliation")}
    independent_impls = [p for p in people if p.get("role") == "implementer"
                         and p.get("independence") == "INDEPENDENT"]

    reproduced = [r for r in records if r.get("reproduced_by")]
    external = [r for r in records if r.get("reproduced_by")
                and r.get("reproduced_by") != r.get("participant")]
    # 干跑不进分母：同操作者跑两遍不是外部复现。
    counted = [r for r in records if r.get("dry_run") is not True]
    if counted:
        rate = round(len([r for r in external if r.get("dry_run") is not True]) / len(counted), 4)
    else:
        rate = "UNDEFINED"

    disclosed = [r for r in counted if "coi" in r]
    coi_rate = round(len(disclosed) / len(counted), 4) if counted else "UNDEFINED"

    cycle = [d.get("cycle_days") for d in disputes if isinstance(d.get("cycle_days"), (int, float))]
    cycle_days = round(sum(cycle) / len(cycle), 2) if cycle else "UNDEFINED"

    gaps_year = [i for i in issues if i.get("official_verdict") and i.get("third_party_verdict")
                 and i["official_verdict"] != i["third_party_verdict"]]
    gap_metric = len(gaps_year) if issues else "UNDEFINED"

    found = [i for i in issues if i.get("found_by") and i.get("found_by") != "official"]
    return {
        "independent_implementations": len(independent_impls),
        "independent_organisations": len(independent_orgs),
        "external_reproduction_rate": rate,
        "independently_found_issues": len(found),
        "dispute_cycle_days": cycle_days,
        "coi_disclosure_rate": coi_rate,
        "official_vs_third_party_gap": gap_metric,
        "fixed_and_open_issues": {
            "fixed": len([i for i in issues if i.get("status") == "fixed"]),
            "open": len([i for i in issues if i.get("status") != "fixed"]),
        },
        "node_count": len(nodes),
        "independent_node_count": len([n for n in nodes
                                       if n.get("independence") == "INDEPENDENT"]),
        "records": len(records),
        "reproduced_records": len(reproduced),
    }


def declared_metric_mismatch(data: dict) -> list:
    """自报值与算出来的值不一致就红：和令 §八 对着干的最省事做法是改数字。"""
    declared = data.get("declared") or {}
    computed = compute_metrics(data)
    gaps = []
    for key, value in declared.items():
        if key not in computed:
            gaps.append({"code": "DECLARED_METRIC_UNKNOWN", "detail": key})
        elif computed[key] != value:
            gaps.append({"code": "DECLARED_METRIC_DIFFERS",
                         "detail": f"{key}: declared={value!r} computed={computed[key]!r}"})
    return gaps


def split_exceptions(gaps: list, exceptions) -> tuple:
    """把"已登记、已归属、仍未解决"的缺口降级为 findings，其余仍是 gap。

    例外只允许 ``status: OPEN``：写 ``RESOLVED`` 而无证据的，等于把缺口藏起来，
    所以那种情况原样留在 gaps 里。这是本仓处理"已知且长期未解"的既有做法——
    记下来、写上归属和下一步，而不是把判据改松。
    """
    by_code = {}
    for item in exceptions or []:
        if isinstance(item, dict) and item.get("status") == "OPEN":
            by_code[item.get("code")] = item
    gaps_out, findings = [], []
    for gap in gaps:
        item = by_code.get(gap.get("code"))
        if item:
            findings.append({**gap, "owner": item.get("owner"),
                             "next_step": item.get("next_step"),
                             "status": "OPEN"})
        else:
            gaps_out.append(gap)
    return gaps_out, findings


def summarise(data: dict, root: str = ".") -> dict:
    official = data.get("official_org") or ""
    gaps = (participant_gaps(data.get("participants"), official)
            + record_gaps(data.get("records"), root)
            + node_gaps(data.get("nodes"), official)
            + dispute_gaps(data.get("disputes"))
            + power_gaps(data.get("powers"), official)
            + acceptance_gaps(data.get("capabilities"), root)
            + declared_metric_mismatch(data))
    gaps, findings = split_exceptions(
        gaps, (data.get("exceptions") or [])
        + ((data.get("powers") or {}).get("exceptions") or []))
    capability_gaps = [g for g in gaps + findings
                       if str(g.get("code", "")).startswith("CAPABILITY")]
    metrics = compute_metrics(data)
    established = bool(
        metrics["independent_implementations"] > 0
        and metrics["independent_organisations"] > 0
        and metrics["external_reproduction_rate"] not in ("UNDEFINED", 0, 0.0)
        and not capability_gaps
        and not gaps
    )
    return {"gaps": gaps, "findings": findings, "metrics": metrics,
            "established": established, "ok": not gaps,
            "accepted": not capability_gaps,
            "network_established": established}


def load(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)