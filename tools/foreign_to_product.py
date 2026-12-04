"""The ledger of what foreign evidence actually reached the product.

Rounds 101-107 produced seven readings from three foreign corpora. Only one of
them changed code that ships (`uibc_core/receipt_only.py`). The rest live in
`tools/`. That asymmetry is the honest state of this line, and it is easy to
lose: a reading file sitting in `docs/` looks the same whether or not anything
downstream can call it.

So this tool does not hand-write the ledger. It rebuilds it:

- every reading is read fresh, its digest recomputed, and a small set of claims
  pulled out of it by field path (a missing field is an error, not a blank);
- the one product entry is not described but *re-run*: the four foreign fixtures
  go through `uibc_core.receipt_only.verify_detached_receipt` again, and the
  verdicts must equal the ones the reading recorded. If the module drifts, the
  ledger fails instead of repeating a stale sentence.

Output: `docs/foreign-to-product.json` (machine) and `docs/FOREIGN-TO-PRODUCT.md`
(rendered from that JSON, same run). `tests/test_foreign_to_product.py` asserts
the committed copies equal a fresh rebuild, so the ledger cannot be edited by
hand into agreement.

Run: python tools/foreign_to_product.py [--write|--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

JSON_OUT = ROOT / "docs" / "foreign-to-product.json"
MD_OUT = ROOT / "docs" / "FOREIGN-TO-PRODUCT.md"
ENTRY_READING = ROOT / "docs" / "ccs-detached-sig-entry.json"
ENTRY_CORPUS = ROOT / "docs" / "foreign-vectors" / "ccs-detached-sig-v1"

# What each round measured, keyed by the reading file it wrote. Paths are
# explicit so a renamed key breaks the build rather than silently producing [].
ROUNDS = (
    {
        "round": 101,
        "corpus": "foreign-vectors (@zambodotdev)",
        "kind": "vectors",
        "reading": "docs/foreign-vectors-crossrun.json",
        "claims": (
            ("vectors_total", ("vector_count",)),
            ("legs_matching", ("summary", "match_all_legs")),
            ("key_binding_match", ("key_binding", "match")),
            ("receipt_chain_all_match", ("receipt_chain", "rows"), "all:entry_hash_match"),
        ),
    },
    {
        "round": 102,
        "corpus": "foreign-vectors (@zambodotdev) / negative fixtures",
        "kind": "negative",
        "reading": "docs/foreign-negative-receipts.json",
        "claims": (
            ("all_refusals_landed", ("summary", "all_refusals_landed")),
            ("cases_from_their_bytes", ("summary", "from_their_bytes")),
            ("cases_constructed", ("summary", "constructed")),
        ),
    },
    {
        "round": 103,
        "corpus": "agent-receipts@0.1.0",
        "kind": "vectors",
        "reading": "docs/agent-receipts-crossrun.json",
        "claims": (
            ("cases", ("summary", "cases")),
            ("payload_hash_match", ("summary", "payload_hash_match")),
            ("signature_verdict_match", ("summary", "signature_verdict_match")),
            ("errors_match", ("summary", "errors_match")),
        ),
    },
    {
        "round": 104,
        "corpus": "ccs-conformance-vectors / canonicalization-v1",
        "kind": "adversarial",
        "reading": "docs/ccs-canonicalization-crossrun.json",
        "claims": (
            ("assertions_passed", ("summary", "assertions_passed")),
            ("assertions", ("summary", "assertions")),
            ("manifest_pinned", ("manifest", "pinned")),
            ("manifest_ok", ("manifest", "ok")),
        ),
    },
    {
        "round": 105,
        "corpus": "ccs-conformance-vectors / detached-sig-v1",
        "kind": "adversarial",
        "reading": "docs/ccs-detached-sig-crossrun.json",
        "claims": (
            ("cases_match_expected", ("cases_match_expected",)),
            ("manifest_pinned_ok", ("manifest", "pinned_ok")),
            ("manifest_pinned_total", ("manifest", "pinned_total")),
            ("cross_case_ok", ("cross_case_ok",)),
        ),
    },
    {
        "round": 106,
        "corpus": "ccs-conformance-vectors / detached-sig-v1",
        "kind": "attribution",
        "reading": "docs/ccs-detached-sig-gate-order.json",
        "claims": (
            ("labels_agree", ("labels_agree",)),
            ("labels_total", ("labels_total",)),
            ("false_negatives_if_envelope_canonical_required", ("false_negatives_if_envelope_canonical_required",)),
        ),
    },
    {
        "round": 107,
        "corpus": "ccs-conformance-vectors / detached-sig-v1",
        "kind": "product_entry",
        "reading": "docs/ccs-detached-sig-entry.json",
        "claims": (
            ("shape_matches", ("shape_matches",)),
            ("verdicts_total", ("verdicts_total",)),
            ("distinct_verdicts", ("distinct_verdicts",)),
            ("read_only", ("read_only",)),
            ("provenance_false_everywhere", ("provenance_false_everywhere",)),
        ),
    },
    {
        "round": 109,
        "corpus": "ccs-conformance-vectors / mustfail-v1",
        "kind": "coverage",
        "reading": "docs/ccs-mustfail-coverage.json",
        "claims": (
            ("vectors_total", ("vectors_total",)),
            ("must_fail_total", ("must_fail_total",)),
            ("verdicts_we_issued", ("verdicts_we_issued",)),
            ("verdicts_refused", ("verdicts_refused",)),
            ("dimensions_out_of_our_layer", ("dimensions_state", "out_of_our_layer")),
        ),
    },
    {
        "round": 110,
        "corpus": "ccs-conformance-vectors / v1.4.0-conformance",
        "kind": "signed_receipts",
        "reading": "docs/ccs-v140-receipts-crossrun.json",
        "claims": (
            ("cases_total", ("cases_total",)),
            ("positives_verified", ("positives_verified",)),
            ("negatives_caught", ("negatives_caught",)),
            ("negatives_total", ("negatives_total",)),
            ("agreement", ("agreement",)),
        ),
    },
    {
        "round": 113,
        "corpus": "ccs-conformance-vectors / v1.4.0-conformance (their valid cases, mutated)",
        "kind": "mutation",
        "reading": "docs/ccs-v140-mutation.json",
        "claims": (
            ("positives_available", ("positives_available",)),
            ("neutral_receipts_applied", ("signature_neutral", "receipts_applied")),
            ("neutral_still_admitted", ("signature_neutral", "still_admitted")),
            ("neutral_false_positives", ("signature_neutral", "false_positives")),
        ),
    },
    {
        "round": 114,
        "corpus": "ccs-conformance-vectors / v1.4.0-conformance (their reason sentences)",
        "kind": "reason_parity",
        "reading": "docs/ccs-v140-reason-parity.json",
        "claims": (
            ("negatives", ("negatives",)),
            ("reason_agrees", ("reason_agrees",)),
            ("ship_their_own_checks", ("cases_shipping_their_own_checks",)),
        ),
    },
    {
        "round": 116,
        "corpus": "ccs-conformance-vectors / v1.4.0-conformance (their negatives, repaired)",
        "kind": "repair",
        "reading": "docs/ccs-v140-repair.json",
        "claims": (
            ("negatives", ("negatives",)),
            ("repair_attempted", ("repair_attempted",)),
            ("admitted_after_repair", ("admitted_after_repair",)),
        ),
    },
    {
        "round": 117,
        "corpus": "ccs-conformance-vectors / v1.4.0-conformance (their chain cases, re-signed here)",
        "kind": "chain_blocked",
        "reading": "docs/ccs-v140-chain-blocked.json",
        "claims": (
            ("cases_with_a_chain_json", ("cases_with_a_chain_json",)),
            ("cases_blocked_to_outsiders", ("cases_blocked_to_outsiders",)),
            ("private_key_files", ("private_key_scan", "private_key_files")),
        ),
    },
    {
        "round": 118,
        "corpus": "docs/outsider-bundle (their 01-allow and 04-tampered, checked without our package)",
        "kind": "outsider_bundle",
        "reading": "docs/outsider-bundle.json",
        "claims": (
            ("files", ("file_count",)),
            ("cases", ("cases",)),
            ("independent_runs", ("independent_runs",)),
            ("selfcheck_ok", ("selfcheck", "ok")),
        ),
    },
    {
        "round": 119,
        "corpus": "the bundle's own output (a stranger's receipt, before one exists)",
        "kind": "outsider_receipt_slot",
        "reading": "docs/independent-run-slot.json",
        "claims": (
            ("slots", ("slots",)),
            ("receipts_found", ("receipts_found",)),
            ("receipts_accepted", ("receipts_accepted",)),
            ("occupied", ("occupied",)),
        ),
    },
    {
        "round": 120,
        "corpus": "docs/outsider-bundle.zip, run as a subprocess and fed to the slot",
        "kind": "outsider_loop",
        "reading": "docs/outsider-loop.json",
        "claims": (
            ("loop_closed", ("loop_closed",)),
            ("runs", ("runs",)),
            ("our_own_dry_run_refused", ("our_own_dry_run", "accepted")),
        ),
    },
    {
        "round": 121,
        "corpus": "the re-issued bundle: receipts pinned to a bundle version, and a hand-written one",
        "kind": "bundle_binding",
        "reading": "docs/outsider-loop.json",
        "claims": (
            ("loop_closed", ("loop_closed",)),
            ("fabrication_accepted", ("fabrication_probe", "accepted")),
        ),
    },
    {
        "round": 122,
        "corpus": "docs/outsider-bundle cases, judged by a Go checker",
        "kind": "third_language",
        "reading": "docs/verifier-languages.json",
        "claims": (
            ("status", ("status",)),
            ("agree_with_python", ("cross_check", "agree_with_python")),
            ("languages", ("languages",)),
        ),
    },
    {
        "round": 123,
        "corpus": "the peer's own repository files and PyPI metadata, snapshotted",
        "kind": "peer_snapshot",
        "reading": "docs/peer-reading-20261203.json",
        "claims": (
            ("peer_rows_with_public_record", ("interop", "with_public_record")),
            ("peer_own_languages", ("implementations", "own_languages")),
            ("corrections_to_our_reading", ("corrections_to_our_earlier_reading",)),
        ),
    },
    {
        "round": 124,
        "corpus": "the challenge the bundle ships and the slot that reads it",
        "kind": "challenge_boundary",
        "reading": "docs/independent-run-slot.json",
        "claims": (
            ("challenge_issued", ("challenge", "bundle_challenge", "sha256")),
            ("one_receipt_per_case", ("challenge", "one_receipt_per_case")),
            ("receipts_accepted", ("receipts_accepted",)),
            ("occupied", ("occupied",)),
        ),
    },
    {
        "round": 125,
        "corpus": "the ledger of issued challenges and the invitation that carries one",
        "kind": "challenge_ledger",
        "reading": "docs/outsider-loop.json",
        "claims": (
            ("issued", ("challenge_ledger", "issued")),
            ("spent_by_this_run", ("challenge_ledger", "spent_by_this_run")),
            ("unissued_challenge_refused", ("challenge_ledger", "unissued_challenge_refused")),
            ("two_challenges_two_runs", ("challenge_ledger", "two_challenges_two_runs")),
        ),
    },
    {
        "round": 126,
        "corpus": "the issue date on each challenge and the run time on each receipt",
        "kind": "challenge_timing",
        "reading": "docs/outsider-loop.json",
        "claims": (
            ("backdated_refused", ("backdating_probe", "accepted")),
            ("fabricator_with_a_time_still_accepted", ("challenge_probe", "accepted")),
        ),
    },
    {
        "round": 127,
        "corpus": "the date each receipt landed, recorded by the merge rather than by the runner",
        "kind": "arrival",
        "reading": "docs/outsider-loop.json",
        "claims": (
            ("run_after_arrival_refused", ("arrival_probe", "accepted")),
            ("loop_runs_judged_with_an_arrival", ("slot_verdicts",), "len"),
        ),
    },
    {
        "round": 128,
        "corpus": "the window GitHub assigned to the pull request that carried the file",
        "kind": "arrival_bracket",
        "reading": "docs/arrival-third-clock.json",
        "claims": (
            ("arrivals_before_the_pull_request", ("counts", "before_the_pull_request")),
            ("arrivals_after_it_closed", ("counts", "after_the_pull_request_closed")),
        ),
    },
    {
        "round": 129,
        "corpus": "whether a receipt's arrival has a window outside this repository",
        "kind": "arrival_count",
        "reading": "docs/outsider-loop.json",
        "claims": (
            ("bracketed_run_counts", ("bracket_probe", "bracketed")),
            ("unbracketed_run_does_not_count", ("bracket_probe", "unbracketed")),
        ),
    },
    {
        "round": 130,
        "corpus": "the two doors a receipt can come in by, kept as two numbers",
        "kind": "channel_split",
        "reading": "docs/mail-channel.json",
        "claims": (
            ("bracketed_runs", ("totals", "bracketed")),
            ("mail_runs", ("totals", "unbracketed")),
        ),
    },
    {
        "round": 131,
        "corpus": "the stored count against a formula recomputed from the receipts and the two logs",
        "kind": "standing_formula",
        "reading": "docs/standing-formula.json",
        "claims": (
            ("counted", ("counted",)),
            ("disagreements_with_the_reading", ("mismatches",), "len"),
        ),
    },
    {
        "round": 132,
        "corpus": "the standing page printing a count the formula supports",
        "kind": "count_source",
        "reading": "docs/our-standing.json",
        "claims": (
            ("formula_agrees", ("ours", "independent_data", "count_formula", "agrees")),
            ("independent_party_runs", ("ours", "independent_data", "independent_party_runs")),
        ),
    },
    {
        "round": 133,
        "corpus": "every rule run in order, as one verdict",
        "kind": "chain",
        "reading": "docs/trust-check.json",
        "claims": (
            ("all_steps_agree", ("pass",)),
            ("failed_steps", ("failed",), "len"),
        ),
    },
    {
        "round": 134,
        "corpus": "the same chain on four interpreters",
        "kind": "matrix",
        "reading": "docs/trust-matrix.json",
        "claims": (
            ("versions_green", ("ran_count",)),
            ("all_green", ("all_green",)),
            ("ci_observed", ("ci_matrix", "observed")),
        ),
    },
    {
        "round": 135,
        "corpus": "one planted inconsistency, caught per interpreter",
        "kind": "negative-control",
        "reading": "docs/trust-negative.json",
        "claims": (
            ("versions_caught", ("ran_count",)),
            ("all_caught", ("all_caught",)),
            ("planted_step", ("plant", "must_be_caught_by")),
        ),
    },
    {
        "round": 136,
        "corpus": "the first CI run of the chain, and what it caught",
        "kind": "ci-observation",
        "reading": "docs/trust-negative.json",
        "claims": (
            ("versions_caught", ("ran_count",)),
            ("all_caught", ("all_caught",)),
        ),
    },
    {
        "round": 137,
        "corpus": "the base oracle's red line, case by case",
        "kind": "explained-red",
        "reading": "docs/trusted-verify.json",
        "claims": (
            ("cases_total", ("cases",), "len"),
            ("disagreeing", ("disagreeing",), "len"),
            ("base_verifier", ("base_verifier_versions",)),
        ),
    },
)

ROUNDS_WITHOUT_READING = {
    "108": "the ledger itself — it produced this file, not a reading",
}

PRODUCT_ENTRY = {
    "round": 107,
    "module": "uibc_core.receipt_only",
    "callable": "verify_detached_receipt",
    "why_only_this_one": (
        "第 101–106 轮量的是别人发布的东西，测量留在 tools/ 里就够了。第 107 轮的发现是一个"
        "调用方必须能调用的规则，所以只有它挣到一个产品模块。为了让东西看着齐全而多加模块，"
        "是让产品变宽，不是变真。"
    ),
}


def _reduce(value, how: str | None):
    """Optional fold for claims that are a property of a list rather than a scalar."""
    if how is None:
        return value
    kind, _, field = how.partition(":")
    if kind == "all":
        rows = value
        return {"count": len(rows), "all_true": all(bool(r.get(field)) for r in rows)}
    if kind == "len":
        return len(value)
    raise SystemExit("unknown reduce %r" % how)


def _get(doc: dict, path: tuple[str, ...]):
    cur = doc
    for key in path:
        if not isinstance(cur, dict) or key not in cur:
            raise SystemExit("missing field %s in %s" % (".".join(path), "reading"))
        cur = cur[key]
    return cur


def _file_digest(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def _rerun_product_entry(reading: dict) -> dict:
    """Call the shipped entry on the foreign fixtures and compare to the reading."""
    from uibc_core.receipt_only import verify_detached_receipt  # noqa: PLC0415

    manifest = json.loads((ENTRY_CORPUS / "manifest.json").read_text(encoding="utf-8"))
    rows = []
    for row in reading["rows"]:
        report = verify_detached_receipt(ENTRY_CORPUS / row["case"])
        rows.append(
            {
                "case": row["case"],
                "verdict_now": report["verdict"],
                "verdict_in_reading": row["our_verdict"],
                "agrees": report["verdict"] == row["our_verdict"],
                "not_judged_now": report["not_judged"],
                "their_label": manifest["expected_results"][row["case"]],
                "provenance": report["provenance"],
            }
        )
    distinct = sorted({r["verdict_now"] for r in rows})
    return {
        "module_importable": True,
        "cases_replayed": len(rows),
        "all_verdicts_agree_with_reading": all(r["agrees"] for r in rows),
        "distinct_verdicts_now": len(distinct),
        "verdicts": distinct,
        "provenance_false_on_every_row": all(r["provenance"] is False for r in rows),
        "rows": rows,
    }


def build() -> dict:
    entries = []
    for spec in ROUNDS:
        doc = json.loads((ROOT / spec["reading"]).read_text(encoding="utf-8"))
        claims = [
            {"claim": c[0], "value": _reduce(_get(doc, c[1]), c[2] if len(c) > 2 else None)}
            for c in spec["claims"]
        ]
        entries.append(
            {
                "round": spec["round"],
                "corpus": spec["corpus"],
                "kind": spec["kind"],
                "reading": spec["reading"],
                "reading_sha256": _file_digest(spec["reading"]),
                "claims": claims,
                "landed_in_product": spec["round"] == PRODUCT_ENTRY["round"],
            }
        )

    reading = json.loads(ENTRY_READING.read_text(encoding="utf-8"))
    replay = _rerun_product_entry(reading)

    corpora = sorted({e["corpus"].split(" / ")[0] for e in entries})
    landed = [e["round"] for e in entries if e["landed_in_product"]]
    tools_only = [e["round"] for e in entries if not e["landed_in_product"]]

    return {
        "what": "which foreign reading changed code that ships, and which did not",
        "rounds": entries,
        "rounds_total": len(entries),
        "rounds_without_reading": ROUNDS_WITHOUT_READING,
        "corpora_total": len(corpora),
        "corpora": corpora,
        "landed_in_product": landed,
        "tools_only": tools_only,
        "product_entry": dict(PRODUCT_ENTRY, replay=replay),
        "reading_digests_match": all(
            _file_digest(e["reading"]) == e["reading_sha256"] for e in entries
        ),
        "limit": (
            "七轮读数，一个产品模块。这不是广度声明，而是“形状上是调用方必须能调用的规则”的发现计数。"
            "landed_in_product 只表示它从 uibc_core 可调用，不表示它对；每份读数各自带着自己的 limit，"
            "这份台账不把其中任何一条复述成保证。"
        ),
    }


def render_md(doc: dict) -> str:
    replay = doc["product_entry"]["replay"]
    lines = [
        "# 外来证据到哪里去了：七轮读数，一个产品模块",
        "",
        "这份台账不是手写的。`tools/foreign_to_product.py` 每次重新读七份读数、重算摘要、",
        "并按字段路径把数字抠出来；唯一那条进了产品代码的判定还会被**重跑一遍**：",
        "四份外来夹具重新走 `uibc_core.receipt_only.verify_detached_receipt`，判决必须与读数里",
        "记的一致。模块漂了，台账就报错，而不是继续复述一句旧话。",
        "",
        "`tests/test_foreign_to_product.py` 断言已提交的两份产物与重新生成的结果逐字节相同，",
        "所以这份表没法被手改成“看起来一致”。",
        "",
        "## 七轮",
        "",
        "| 轮 | 语料 | 类型 | 读数 | 进产品代码 |",
        "|---|---|---|---|---|",
    ]
    for e in doc["rounds"]:
        lines.append(
            "| %d | %s | %s | `%s` | %s |"
            % (e["round"], e["corpus"], e["kind"], e["reading"], "是" if e["landed_in_product"] else "否（只在 `tools/`）")
        )
    lines += [
        "",
        "合计：%d 轮读数、%d 份外来语料、**%d 个产品模块**。"
        % (doc["rounds_total"], doc["corpora_total"], len(doc["landed_in_product"])),
        "",
        "## 读数原文里的数字（每次重建都重新抠一遍）",
        "",
    ]
    for e in doc["rounds"]:
        vals = "、".join("%s=%s" % (c["claim"], json.dumps(c["value"], ensure_ascii=False)) for c in e["claims"])
        lines.append("- 第 %d 轮：%s" % (e["round"], vals))
    lines += [
        "",
        "## 唯一的产品入口，重跑结果",
        "",
        "- 模块 `%s`，函数 `%s`" % (doc["product_entry"]["module"], doc["product_entry"]["callable"]),
        "- 重放夹具 %d 份，判决与读数一致：%s" % (replay["cases_replayed"], "是" if replay["all_verdicts_agree_with_reading"] else "**否**"),
        "- 当前判决词：%s" % "、".join("`%s`" % v for v in replay["verdicts"]),
        "- 每行 `provenance: false`：%s" % ("是" if replay["provenance_false_on_every_row"] else "**否**"),
        "",
        "为什么只有一个是产品模块：" + doc["product_entry"]["why_only_this_one"],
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
    md = render_md(doc)
    payload = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    md_text = md

    if args.check:
        ok = True
        for path, want in ((JSON_OUT, payload), (MD_OUT, md_text)):
            have = path.read_text(encoding="utf-8") if path.exists() else ""
            fresh = have == want
            ok = ok and fresh
            print("%s %s" % ("OK" if fresh else "STALE", path.relative_to(ROOT).as_posix()))
        print("REPLAY %s (%d cases, %s)" % (
            "AGREES" if doc["product_entry"]["replay"]["all_verdicts_agree_with_reading"] else "DISAGREES",
            doc["product_entry"]["replay"]["cases_replayed"],
            "/".join(doc["product_entry"]["replay"]["verdicts"]),
        ))
        return 0 if ok and doc["product_entry"]["replay"]["all_verdicts_agree_with_reading"] else 1

    # One pass is not enough: the entry reading this tool regenerates is itself one
    # of the files it digests, so the first build hashes the previous entry and the
    # page is stale the moment it is written. Write until the freshly rendered bytes
    # equal the bytes on disk, and say so loudly if that does not settle.
    settled = False
    for attempt in range(1, 4):
        for path, text in ((JSON_OUT, payload), (MD_OUT, md_text)):
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        printed = ", ".join(p.relative_to(ROOT).as_posix() for p in (JSON_OUT, MD_OUT))
        again = build()
        again_payload = json.dumps(again, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if again_payload == payload and render_md(again) == md_text:
            print("written: %s (stable after %d pass%s)" % (printed, attempt, "" if attempt == 1 else "es"))
            settled = True
            break
        doc = again
        payload = again_payload
        md_text = render_md(again)
    if not settled:
        print("NOT CONVERGED: the reading did not settle after 3 passes; "
              "the committed page would be stale", file=sys.stderr)
        return 1
    print("REPLAY %s (%d cases)" % (
        "AGREES" if doc["product_entry"]["replay"]["all_verdicts_agree_with_reading"] else "DISAGREES",
        doc["product_entry"]["replay"]["cases_replayed"],
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
