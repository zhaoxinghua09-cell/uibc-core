"""Where do our gates fire on their detached-signature receipts — and in what order?

Round 105 reproduced their four verdicts (PASS, FAIL, FAIL, ERROR) with our
primitives. That told us the *answers* agree. It did not tell us whether our
*gates* agree, and those are different things: the same FAIL can be produced by
a parser that refuses whitespace and by a signature check that fails on a valid
parse. If the reason differs, a reader who matches labels has learned less than
they think.

So this tool walks their four files through our gates in our order and records
the first gate that fires for each one:

  G1 envelope is canonical JSON by RFC 8785 (aee._strict_payload_parse)
  G2 envelope parses, with duplicate member names refused
  G3 the `signed_payload` string is itself canonical for its own object
  G4 the payload object is the envelope minus the payload member
  G5 the embedded key's fingerprint matches what the receipt declares
  G6 the Ed25519 signature verifies over the payload *string as given*

G1 is the one that matters and the one nobody would guess: **all four receipts
fail it**, because they are pretty-printed with two-space indentation while
`aee._strict_payload_parse` requires the raw bytes to already be canonical. The
envelope is not canonical; the payload inside it is (G3 passes on all three
parsable cases). Those two facts sit in the same file, and a verifier that
collapses them either refuses four valid receipts or accepts a padded payload -
neither of which is the rule their protocol actually states.

Run: python tools/ccs_detached_sig_gate_order.py [--out docs/ccs-detached-sig-gate-order.json]
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from uibc_core import aee, ed25519  # noqa: E402
from uibc_core.canonical import canonicalize  # noqa: E402

VENDOR = Path(__file__).resolve().parents[1] / "docs" / "foreign-vectors" / "ccs-detached-sig-v1"
CASES = (
    "detached-allow.json",
    "detached-payload-tamper.json",
    "detached-sig-tamper.json",
    "detached-missing-sig.json",
)
GATES = ("G1", "G2", "G3", "G4", "G5", "G6")


def _first_line(exc: Exception) -> str:
    return str(exc).splitlines()[0][:120]


def walk(root: Path, name: str) -> dict:
    trace = {"case": name, "gates": []}

    def gate(g: str, ok, detail: str, deciding: bool = True) -> bool:
        trace["gates"].append({"gate": g, "ok": ok, "detail": detail, "deciding": deciding})
        return bool(ok)

    raw = (root / name).read_bytes()

    # G1 - our strictest parser, which also demands canonical bytes.
    try:
        aee._strict_payload_parse(raw)
        gate("G1", True, "envelope bytes are canonical", deciding=False)
    except Exception as exc:  # noqa: BLE001 - the refusal reason is the reading
        # Deciding=False on purpose: G1 is our package-level strictness, not the
        # receipt's own rule. Letting it decide would turn their one valid
        # receipt into a FAIL - measured below as a false negative.
        gate("G1", False, "refused: " + _first_line(exc), deciding=False)

    # G2 - parses, with duplicate members refused. Deliberately tolerant of
    # whitespace: what a signature over a payload string can survive.
    try:
        receipt = json.loads(raw.decode("utf-8"), object_pairs_hook=aee._reject_dup_pairs)
        gate("G2", True, "parsed, no duplicate member names")
    except Exception as exc:  # noqa: BLE001
        gate("G2", False, "refused: " + _first_line(exc))
        receipt = None

    if receipt is None:
        trace["first_failing_gate"] = "G2"
        trace["verdict"] = "REFUSED_AT_PARSE"
        return trace

    payload_text = receipt.get("signed_payload")
    body = {k: v for k, v in receipt.items() if k not in ("signed_payload", "signature")}

    # G3 - is the payload string canonical for its own object?
    payload_obj = None
    try:
        payload_obj = json.loads(payload_text, object_pairs_hook=aee._reject_dup_pairs)
        same = canonicalize(payload_obj) == payload_text.encode("utf-8")
        gate("G3", same, "payload string is canonical" if same else "payload string is not canonical for its object")
    except Exception as exc:  # noqa: BLE001
        gate("G3", False, "payload is not parseable JSON: " + _first_line(exc))

    # G4 - payload object == envelope minus the payload member.
    same_body = payload_obj is not None and payload_obj == body
    gate("G4", same_body, "payload equals the envelope body" if same_body else "payload differs from the envelope body")

    # G5 - key binding, recomputed.
    pem = receipt.get("verification", {}).get("public_key")
    declared = receipt.get("verification", {}).get("public_key_fingerprint", "")
    bound = False
    raw_key = None
    if isinstance(pem, str) and pem.strip():
        import hashlib

        der = base64.b64decode("".join(line for line in pem.splitlines() if "PUBLIC KEY" not in line))
        full = "sha256:" + hashlib.sha256(der).hexdigest()
        bound = full.startswith(declared)
        raw_key = der[-32:] if len(der) == 44 else der
    gate("G5", bound, "declared fingerprint is a prefix of the recomputed one" if bound else "declared fingerprint does not match")

    # G6 - signature over the payload string *as given* (no re-canonicalisation).
    sidecar = root / (name + ".sig")
    if not sidecar.is_file():
        gate("G6", False, "MISSING: no sidecar file")
        trace["first_failing_gate"] = "G6"
        trace["verdict"] = "ERROR"
        trace["note"] = "missing evidence, not a rejection - the gate did not judge anything"
        return trace

    sig = base64.b64decode(sidecar.read_text(encoding="utf-8").strip())
    ok = bool(raw_key) and isinstance(payload_text, str) and ed25519.verify(raw_key, payload_text.encode("utf-8"), sig)
    gate("G6", ok, "signature verifies" if ok else "signature does not verify")

    first = next((g["gate"] for g in trace["gates"] if g["deciding"] and not g["ok"]), None)
    trace["first_failing_gate"] = first
    trace["verdict"] = "PASS" if first is None else "FAIL"
    trace["first_failing_gate_any"] = next((g["gate"] for g in trace["gates"] if not g["ok"]), None)
    # What our strictest rule would say if we let it decide: the column that
    # shows the cost of conflating "package must be canonical" with "receipt must be".
    trace["verdict_if_envelope_canonical_required"] = (
        trace["verdict"] if any(g["gate"] == "G1" and g["ok"] for g in trace["gates"]) else "FAIL"
    )
    return trace


def run(root: Path = VENDOR) -> dict:
    traces = [walk(root, name) for name in CASES]
    expected = json.loads((root / "manifest.json").read_text(encoding="utf-8"))["expected_results"]
    for trace in traces:
        trace["their_label"] = expected.get(trace["case"])

    fires = {g: [t["case"] for t in traces if any(x["gate"] == g and not x["ok"] for x in t["gates"])] for g in GATES}
    deciding_fires = {
        g: [t["case"] for t in traces if any(x["gate"] == g and x["deciding"] and not x["ok"] for x in t["gates"])]
        for g in GATES
    }
    false_negatives = [
        t["case"]
        for t in traces
        if t["their_label"] == "PASS" and t["verdict_if_envelope_canonical_required"] != "PASS"
    ]

    return {
        "corpus": "ccs-conformance-vectors / detached-sig-v1",
        "question": "which of our gates fires first on their receipts, and does the label alone tell us that?",
        "traces": traces,
        "gate_fires": fires,
        "gate_fires_deciding": deciding_fires,
        "false_negatives_if_envelope_canonical_required": false_negatives,
        "labels_agree": sum(1 for t in traces if t["verdict"] == t["their_label"]),
        "labels_total": len(traces),
        "findings": {
            "G1_fires_on_all_four": len(fires["G1"]) == 4,
            "G3_passes_on_every_parsable_payload": all(
                x["ok"] for t in traces for x in t["gates"] if x["gate"] == "G3"
            )
            and all(
                any(x["gate"] == "G3" for x in t["gates"]) for t in traces
            ),
            "payload_tamper_stops_at_G3_not_G6": next(
                t["first_failing_gate"] for t in traces if t["case"] == "detached-payload-tamper.json"
            )
            == "G3",
            "G1_alone_would_flip_the_valid_receipt_to_FAIL": false_negatives == ["detached-allow.json"],
            "envelope_canonical_is_not_a_precondition_for_the_signature": next(
                x["ok"] for t in traces for x in t["gates"] if t["case"] == "detached-allow.json" and x["gate"] == "G6"
            ),
        },
        "reading": (
            "Their envelope is pretty-printed and fails our canonical-bytes parser (G1) on all four files, "
            "while their signed_payload string is canonical under our JCS on every parsable case (G3). "
            "Both facts live in the same file. A verifier that treats 'the envelope must be canonical' as a "
            "precondition refuses four receipts their protocol accepts; a verifier that treats 'the payload need "
            "not be canonical' as harmless accepts a padded payload. Our gates separate the two, and that separation "
            "is what makes the 4/4 of round 105 a statement about verdicts rather than about luck."
        ),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/ccs-detached-sig-gate-order.json")
    args = ap.parse_args()
    result = run()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(result, fh, indent=2, sort_keys=True, ensure_ascii=False)
        fh.write("\n")

    print(f"labels {result['labels_agree']}/{result['labels_total']}")
    for trace in result["traces"]:
        first = trace["first_failing_gate"] or "-"
        print(f"  {trace['case']:32s} first_fail={first:4s} verdict={trace['verdict']:8s} theirs={trace['their_label']}")
    for g in GATES:
        print(f"  {g} fires on {len(result['gate_fires'][g])}/4: {', '.join(result['gate_fires'][g]) or '-'}")

    ok = result["labels_agree"] == result["labels_total"] and result["findings"]["G1_fires_on_all_four"]
    return 0 if ok else 3


if __name__ == "__main__":
    raise SystemExit(main())
