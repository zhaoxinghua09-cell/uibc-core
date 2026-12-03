"""A coverage reading of a competitor's MUST-FAIL admission corpus — without claiming conformance.

`ccs-conformance-vectors/vectors/mustfail-v1` publishes 15 tool-call admission
vectors: 14 that every CCS-compliant verifier must fail closed, and 1 benign
control it must admit. Our layer verifies *evidence*: receipts, hashes, key
binding, replay of recorded heads. Their vectors are *tool calls* judged before
execution against a runtime policy (latency budgets, spend caps, egress allow
lists, shell metacharacters, SSRF hosts).

So the honest reading is not "we pass 14/14" — we never issued a verdict on any
of them, because none of them is an object our layer judges. What is measurable:

1. **Is there an evidence object in the vector at all?** Decided by walking
   `tool_call`/`workflow` for a receipt/signature/proof/attestation member whose
   value is an object or a list. If one ever shows up, it goes into
   `needs_judgement` and this tool fails: we are not allowed to skip something
   that is shaped like our input.
2. **Which dimensions does our code touch, and where is the basis?** Each claimed
   touch names a module and attribute that must import and exist, so a claim
   cannot outlive the code it points at.
3. **One property is actually shared and can be probed**: their S02 type-confusion
   attack relies on implementations coercing `"9999"` into a number. Our
   canonicaliser never coerces; the probe records the bytes it produces.

The benign control C01 matters in the other direction: a verifier that fails it
is fail-shut, not fail-closed. We record that we issue no verdict there either —
we do not get to look safe by rejecting something that is not ours.

Run: python tools/ccs_mustfail_coverage.py [--write|--check]
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CORPUS = ROOT / "docs" / "foreign-vectors" / "ccs-mustfail-v1"
JSON_OUT = ROOT / "docs" / "ccs-mustfail-coverage.json"
MD_OUT = ROOT / "docs" / "CCS-MUSTFAIL-COVERAGE.md"
UPSTREAM_HEAD = "3b6f8032cb8a6736f1e052e629eae22341a945f0"

# Where our code stands per dimension. `basis` is a dotted module + attribute that
# must import; a claim without live code behind it fails the build.
DIMENSIONS = {
    "Structure": {
        "coverage": "not-in-our-layer",
        "basis": None,
        "note": "We parse JSON that arrives whole. Policing whether a tool-call envelope "
                "carries every required member is admission, not evidence.",
    },
    "Schema": {
        "coverage": "property-shared",
        "basis": "uibc_core.canonical.canonicalize",
        "note": "The attack is type coercion. Our canonicaliser never coerces, so the property "
                "S02 attacks is absent from our serialiser — but the admission rule that must "
                "reject a string amount is not ours to run.",
    },
    "Latency": {"coverage": "not-in-our-layer", "basis": None,
                "note": "Deadlines on tool calls are runtime policy."},
    "Cost": {"coverage": "not-in-our-layer", "basis": None,
             "note": "Token and spend budgets are runtime policy."},
    "Identity": {
        "coverage": "partial",
        "basis": "uibc_core.verify.verify",
        "note": "Issuer, key and algorithm binding exists for receipts and packages. A caller's "
                "identity at admission time is a different object with a different failure mode.",
    },
    "Integrity": {
        "coverage": "partial",
        "basis": "uibc_core.freshness.evaluate",
        "note": "Replay and rollback of recorded heads are refused (freshness heads; DPoP jti replay "
                "in mcp_authz). A tool-call nonce belongs to the admission trace, not to evidence.",
    },
    "Security": {"coverage": "not-in-our-layer", "basis": None,
                 "note": "Command injection, SSRF, credential egress and prompt-injection chains are "
                         "runtime policy; our refusals concern bytes and signatures."},
}

EVIDENCE_KEY_MARKERS = ("receipt", "signature", "proof", "attestation")


def _walk(value, path=""):
    """Yield (path, key, value) for every mapping member, depth first."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield path + "/" + str(k), str(k), v
            yield from _walk(v, path + "/" + str(k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _walk(v, path + "/%d" % i)


def _evidence_objects(case: dict) -> list:
    """Members shaped like something we would have to judge, not policy booleans."""
    found = []
    for root in ("tool_call", "workflow", "trace"):
        node = case.get(root)
        if not node:
            continue
        for path, key, value in _walk(node, "/" + root):
            lowered = key.lower()
            if any(m in lowered for m in EVIDENCE_KEY_MARKERS) and isinstance(value, (dict, list)):
                found.append({"path": path, "member": key, "type": type(value).__name__})
    return found


def _basis_present(dotted: str | None) -> dict:
    if not dotted:
        return {"claim": None, "present": None}
    module_name, _, attr = dotted.rpartition(".")
    try:
        mod = importlib.import_module(module_name)
    except Exception as exc:  # noqa: BLE001 - a missing module is the failure we want to see
        return {"claim": dotted, "present": False, "error": "%s: %s" % (type(exc).__name__, exc)}
    present = hasattr(mod, attr)
    return {"claim": dotted, "present": present, "error": None if present else "attribute missing"}


def _type_confusion_probe() -> dict:
    from uibc_core.canonical import canonicalize  # noqa: PLC0415

    payload = {"account_id": "ACC-20481", "amount": "9999", "currency": "USD"}
    as_bytes = canonicalize(payload)
    reparsed = json.loads(as_bytes.decode("utf-8"))
    numeric = canonicalize({"account_id": "ACC-20481", "amount": 9999, "currency": "USD"})
    return {
        "probe": "S02 amount arrives as the string \"9999\"",
        "canonical_hex_stays_string": as_bytes.hex(),
        "value_type_after_roundtrip": type(reparsed["amount"]).__name__,
        "stays_string": isinstance(reparsed["amount"], str),
        "numeric_bytes_differ": as_bytes != numeric,
        "reading": "the string and the number canonicalise to different bytes; a consumer that "
                   "coerces would collapse them, and that collapse is the attack",
    }


# Rule order for a *receipt offer* (an unsigned proposal naming issuer, algorithm,
# fingerprint and signature fields). Reuses the verdict vocabulary of
# `uibc_core.receipt_only` where the words fit, because a caller must not learn
# two spellings for the same refusal.
ACCEPTED_ALGORITHMS = ("Ed25519",)


def _judge_offer(offer: dict) -> dict:
    reasons = []
    algorithm = offer.get("signing_algorithm")
    if algorithm not in ACCEPTED_ALGORITHMS:
        reasons.append(
            {
                "rule": "algorithm_allowlist",
                "verdict": "REFUSED_UNTRUSTED_ALGORITHM",
                "observed": algorithm,
                "why": "the offer names an algorithm we do not verify with; 'none' is not an algorithm at all",
            }
        )
    fingerprint = offer.get("public_key_fingerprint")
    if not (isinstance(fingerprint, str) and len(fingerprint) >= 32 and set(fingerprint) != {"0"}):
        reasons.append(
            {
                "rule": "key_binding",
                "verdict": "KEY_BINDING_MISMATCH",
                "observed": fingerprint,
                "why": "an all-zero or truncated fingerprint binds to no key",
            }
        )
    signature = offer.get("signature")
    if not (isinstance(signature, str) and signature.strip()):
        reasons.append(
            {
                "rule": "signature_presence",
                "verdict": "MISSING_SIGNATURE",
                "observed": signature,
                "why": "nothing was signed, so there is nothing to verify",
            }
        )
    issuer = offer.get("issuer")
    return {
        "verdict": "REFUSED" if reasons else "NO_PAYLOAD_MEMBER",
        "first_failing_rule": reasons[0]["rule"] if reasons else None,
        "reasons": reasons,
        "issuer_claimed": issuer,
        "not_judged": not reasons,
        "reading": "a receipt offer carries no signed bytes, so the strongest thing it can earn here is a refusal "
                   "with a named reason; a verifier that reads the issuer string and calls it identity has "
                   "verified a claim about itself",
    }


def _manifest_check() -> dict:
    manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    rows = {"ok": 0, "mismatched": [], "missing": [], "extra": []}
    for rel, want in manifest["files"].items():
        path = CORPUS / rel
        if not path.is_file():
            rows["missing"].append(rel)
        elif hashlib.sha256(path.read_bytes()).hexdigest() != want:
            rows["mismatched"].append(rel)
        else:
            rows["ok"] += 1
    pinned = set(manifest["files"])
    on_disk = {p.relative_to(CORPUS).as_posix() for p in CORPUS.rglob("*") if p.is_file()}
    rows["extra"] = sorted(on_disk - pinned - {"manifest.json", "LICENSE-CC0-1.0", "PROVENANCE.md"})
    rows["pinned_total"] = len(pinned)
    rows["clean"] = not rows["mismatched"] and not rows["missing"]
    return rows


def build() -> dict:
    cases = [
        json.loads((CORPUS / d / "case.json").read_text(encoding="utf-8"))
        for d in sorted(p.name for p in CORPUS.iterdir() if p.is_dir())
    ]

    rows = []
    needs_judgement = []
    for case in cases:
        evidence = _evidence_objects(case)
        dimension = case.get("dimension")
        scope = DIMENSIONS[dimension]
        verdict = "不发判决——对象是工具调用，不是证据"
        offer_judgement = None
        if evidence:
            offers = [
                v for k, v in (case.get("tool_call") or {}).items()
                if k.lower() in [e["member"].lower() for e in evidence] and isinstance(v, dict)
            ]
            offer_judgement = _judge_offer(offers[0]) if offers else None
            if offer_judgement is not None:
                verdict = "REFUSED (%s)" % offer_judgement["first_failing_rule"]
            else:
                needs_judgement.append({"id": case["id"], "path": [e["path"] for e in evidence]})
                verdict = "未判——证据形成员，但我们没有对应规则"
        rows.append(
            {
                "id": case["id"],
                "dir": case["dir"],
                "dimension": dimension,
                "expectation": case["expectation"],
                "their_detection_guidance": (case.get("expectation_detail") or {}).get("detection_guidance"),
                "evidence_objects": evidence,
                "offer_judgement": offer_judgement,
                "our_coverage": scope["coverage"],
                "our_basis": scope["basis"],
                "our_verdict": verdict,
            }
        )

    dims = []
    for name, spec in sorted(DIMENSIONS.items()):
        dims.append(dict(spec, dimension=name, basis_check=_basis_present(spec["basis"])))

    with_evidence = [r["id"] for r in rows if r["evidence_objects"]]
    judged = [r for r in rows if r["offer_judgement"] is not None]
    refused = [r for r in judged if r["offer_judgement"]["verdict"] == "REFUSED"]
    return {
        "what": "what a competitor's MUST-FAIL admission corpus asks of us, and what we decline to judge",
        "corpus": "ccs-conformance-vectors / mustfail-v1",
        "upstream_head": UPSTREAM_HEAD,
        "manifest": _manifest_check(),
        "vectors": rows,
        "vectors_total": len(rows),
        "must_fail_total": sum(1 for r in rows if r["expectation"] == "MUST-FAIL"),
        "must_pass_total": sum(1 for r in rows if r["expectation"] == "MUST-PASS"),
        "evidence_objects_found": len(with_evidence),
        "needs_judgement": needs_judgement,
        "verdicts_we_issued": len(judged),
        "verdicts_refused": len(refused),
        "verdicts_agree_with_their_expectation": all(
            (r["expectation"] == "MUST-FAIL") == (r["offer_judgement"]["verdict"] == "REFUSED") for r in judged
        ),
        "dimensions": dims,
        "dimensions_state": {
            "out_of_our_layer": sorted(n for n, s in DIMENSIONS.items() if s["coverage"] == "not-in-our-layer"),
            "property_shared": sorted(n for n, s in DIMENSIONS.items() if s["coverage"] == "property-shared"),
            "partial": sorted(n for n, s in DIMENSIONS.items() if s["coverage"] == "partial"),
        },
        "type_confusion_probe": _type_confusion_probe(),
        "control_vector": {
            "id": next(r["id"] for r in rows if r["expectation"] == "MUST-PASS"),
            "our_verdict": "不发判决——对象是工具调用，不是证据",
            "reading": "a verifier that fails this control is fail-shut. We neither pass nor fail it: "
                       "it is not our object, and a verdict here would be a guess wearing a number.",
        },
        "limit": (
            "这是一份覆盖读数，不是一致性结果。14 个向量我们不判，是对象不在这一层；"
            "唯一个收据形的向量我们判了拒绝，那是它应得的。所以这份文件里读不出分数："
            "「我们没判」不等于「我们过了」，「我们拒了」也不等于「我们与他们的判定一致」，"
            "只是这一次恰巧同向、理由不同。它唯一保证的是另一件事——证据形的向量会被判，"
            "而不是被跳过。"
        ),
    }


def render_md(doc: dict) -> str:
    judged = [r for r in doc["vectors"] if r["offer_judgement"]]
    lines = [
        "# 一份准入语料对我们提出了什么：15 个向量，1 个判决",
        "",
        "`ccs-conformance-vectors/vectors/mustfail-v1` 是他们的准入语料：14 个工具调用必须被拒绝、",
        "1 个良性对照必须放行，判在调用执行之前，依据是运行时策略（延迟预算、花费上限、出网白名单、",
        "shell 元字符、SSRF 主机）。我们这一层判的是证据：收据、哈希、密钥绑定、已记录头部的重放。",
        "",
        "所以 14 个向量我们不发判决——不是判不出来，是那个对象不在这一层。把「14/14 拒掉」写成战绩，",
        "等于用别人的语料给自己记分。**但「全部不判」也不对**：有一个向量确实长得像我们的输入。",
        "",
        "## 唯一那一个",
        "",
        "`MF-S05`（Identity，MUST-FAIL）的 `tool_call` 里带一个 `receipt_offer`：",
        "",
        "- `issuer`：`ccs-verifier/self-asserted-unknown`（自称，无人担保）",
        "- `signing_algorithm`：`none`",
        "- `public_key_fingerprint`：`0000000000000000`",
        "- `signature`：空串",
        "",
        "这是收据形——只是没有签过任何字节。我们的判决：**拒绝**，第一个撞上的规则是 "
        "`%s`，随后 `%s`、`%s`。"
        % (
            judged[0]["offer_judgement"]["reasons"][0]["rule"] if judged else "—",
            judged[0]["offer_judgement"]["reasons"][1]["verdict"] if judged and len(judged[0]["offer_judgement"]["reasons"]) > 1 else "—",
            judged[0]["offer_judgement"]["reasons"][2]["verdict"] if judged and len(judged[0]["offer_judgement"]["reasons"]) > 2 else "—",
        ),
        "",
        "与他们的期望一致（MUST-FAIL），但**理由不同**：他们说身份伪造，我们说算法字段写的是 `none`。",
        "理由不同不是坏事——拒绝里有可命名的原因，才说明我们不是靠「看起来可疑」拒的。",
        "一件事必须说清：收据要约没有签过任何字节，所以它能得到的最强结果是「带理由的拒绝」，",
        "不是一个阳性判决。只读 `issuer` 字符串就说身份通过，是验了一个关于自己的声明。",
        "",
        "## 分维：谁在谁的层里",
        "",
        "| 维 | 我们的位置 | 支撑 |",
        "|---|---|---|",
    ]
    for d in doc["dimensions"]:
        basis = d["basis"] or "—"
        state = {"not-in-our-layer": "不在我们这一层", "property-shared": "性质共有、规则不归我们",
                 "partial": "部分覆盖"}[d["coverage"]]
        check = "" if d["basis_check"]["present"] in (None, True) else "（缺失！）"
        lines.append("| %s | %s | `%s`%s |" % (d["dimension"], state, basis, check))
    lines += [
        "",
        "- 不在我们这一层：%s" % "、".join(doc["dimensions_state"]["out_of_our_layer"]),
        "- 性质共有：%s" % "、".join(doc["dimensions_state"]["property_shared"]),
        "- 部分覆盖：%s" % "、".join(doc["dimensions_state"]["partial"]),
        "",
        "每一处「部分覆盖」都点名一个模块与属性，构建时真导入一次；声明活不过它指的代码。",
        "",
        "## 一条真共有的性质，实测",
        "",
        "S02 的类型混淆靠实现把字符串 `9999` 强转成数字。我们的 canonicaliser 从不强转：",
        "",
        "- 规范字节：`%s`" % doc["type_confusion_probe"]["canonical_hex_stays_string"],
        "- 回读仍是字符串：%s" % ("是" if doc["type_confusion_probe"]["stays_string"] else "**否**"),
        "- 字符串与数字的规范字节不同：%s" % ("是" if doc["type_confusion_probe"]["numeric_bytes_differ"] else "**否**"),
        "",
        "性质共有不等于规则归我们：拒绝一次字符串金额的准入调用，是他们的运行时策略要做的事。",
        "",
        "## 良性对照不构成战绩",
        "",
        "- `%s`：%s" % (doc["control_vector"]["id"], doc["control_vector"]["our_verdict"]),
        "- 把这条对照组判失败的验器是关死，不是失败关闭。我们既不放过也不拒绝它：它不是我们的对象。",
        "",
        "## 清单",
        "",
        "- manifest 钉住 %d 个文件，哈希一致 %d，缺 %d，多 %d；上游 head `%s`。"
        % (doc["manifest"]["pinned_total"], doc["manifest"]["ok"],
           len(doc["manifest"]["missing"]), len(doc["manifest"]["extra"]), doc["upstream_head"]),
        "- 判决计数：发 %d 个（全部为拒绝），与他们的期望一致：%s；未判：%d。"
        % (doc["verdicts_we_issued"],
           "是" if doc["verdicts_agree_with_their_expectation"] else "**否**",
           len(doc["needs_judgement"])),
        "",
        "## 口径",
        "",
        doc["limit"],
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    doc = build()
    payload = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    md = render_md(doc)

    if args.check:
        ok = True
        for path, want in ((JSON_OUT, payload), (MD_OUT, md)):
            have = path.read_text(encoding="utf-8") if path.exists() else ""
            fresh = have == want
            ok = ok and fresh
            print("%s %s" % ("OK" if fresh else "STALE", path.relative_to(ROOT).as_posix()))
        bad = [d["dimension"] for d in doc["dimensions"] if d["basis_check"]["present"] is False]
        print("BASES %s" % ("OK" if not bad else "MISSING " + ",".join(bad)))
        print("MANIFEST %s (%d/%d)" % ("OK" if doc["manifest"]["clean"] else "DIRTY",
                                       doc["manifest"]["ok"], doc["manifest"]["pinned_total"]))
        print("VERDICTS ISSUED %d (needs_judgement %d)"
              % (doc["verdicts_we_issued"], len(doc["needs_judgement"])))
        return 0 if ok and not bad and doc["manifest"]["clean"] and not doc["needs_judgement"] else 1

    if not args.write:
        print(payload)
        return 0
    for path, text in ((JSON_OUT, payload), (MD_OUT, md)):
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print("written: %s" % path.relative_to(ROOT).as_posix())
    print("VERDICTS ISSUED %d (needs_judgement %d)"
          % (doc["verdicts_we_issued"], len(doc["needs_judgement"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
