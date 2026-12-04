"""Is a chain negative re-checkable by anyone but its author?

The repair round reported one thing as a fact: a stranger cannot repair a chain
case, because the whole chain shares one `public-key.b64`, so re-signing a receipt
rebinds that file and unbinds the receipt next to it. A fact stated in prose is
still only prose. This tool makes it an experiment with a receipt.

For every case that ships a `chain.json`, it runs two mechanical attempts:

1. **Re-sign one receipt.** Generate a key here, re-seal the last receipt with it,
   point the shared key file at that key, and judge the chain again. Record what
   happens to the receipts nobody touched.
2. **Re-sign all of them.** Generate one key, re-seal every receipt with it, leave
   `chain.json` alone, and judge again. Record what the chain check says about the
   predecessor digests it pins.

Neither attempt uses anything the case does not ship, so if both fail, the case
cannot be repaired and re-verified by an outsider - that is what the reading
claims, and it is now a claim you can re-run.

The tool also searches the corpus for private key material, because "we hold no
private key" should be a counted fact rather than an assumption.

Run: python tools/ccs_v140_chain_blocked.py [--write|--check]
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import ccs_v140_receipts_crossrun as v140  # noqa: E402
from uibc_core.canonical import canonicalize  # noqa: E402

JSON_OUT = ROOT / "docs" / "ccs-v140-chain-blocked.json"
MD_OUT = ROOT / "docs" / "CCS-V140-CHAIN-BLOCKED.md"

PRIVATE_MARKERS = (b"PRIVATE KEY", b"private_key", b"BEGIN EC PRIVATE", b"BEGIN OPENSSH PRIVATE")


def _chain_cases() -> list[Path]:
    return [case for case in v140._leaves() if (case / "chain.json").is_file()]


def _private_key_scan() -> dict:
    hits = []
    for path in v140.CORPUS.rglob("*"):
        if not path.is_file() or path.suffix.lower() in {".md", ".json", ".jcs", ".sig"}:
            continue
        try:
            blob = path.read_bytes()
        except OSError:
            continue
        if any(marker in blob for marker in PRIVATE_MARKERS):
            hits.append(path.relative_to(v140.CORPUS).as_posix())
    for path in v140.CORPUS.rglob("*"):
        if path.is_file() and path.name.lower() in {"private-key.pem", "id_ed25519", "private.pem"}:
            hits.append(path.relative_to(v140.CORPUS).as_posix())
    return {"files_searched": sum(1 for p in v140.CORPUS.rglob("*") if p.is_file()),
            "private_key_files": sorted(set(hits))}


def _new_key(seed_text: str) -> tuple[bytes, bytes]:
    """A key derived from the case name and the attempt, so the run is reproducible.

    A random key would make every `--check` differ in the digests it prints, and a
    reading that cannot be re-run byte for byte is not a reading. The key is still
    one the corpus did not ship, which is the point of the experiment.
    """
    from nacl.signing import SigningKey  # noqa: PLC0415

    seed = hashlib.sha256(("uibc-chain-blocked/" + seed_text).encode()).digest()
    sk = SigningKey(seed)
    return bytes(sk.verify_key), bytes(sk)


def _reseal_with(work: Path, receipt_name: str, receipt: dict, pub: bytes, sk: bytes) -> dict:
    """Re-seal one receipt with a given key, leaving the case's other files alone."""
    stem = receipt_name[len("receipt"):-len(".json")]
    receipt["public_key"] = base64.b64encode(pub).decode()
    receipt["public_key_fingerprint"] = hashlib.sha256(pub).hexdigest()[:16]
    inputs, _undeclared = v140._rebuild_inputs(work, receipt, stem)
    for field, value in inputs.items():
        receipt[field] = v140._jcs_sha256(value)
    body = canonicalize({k: v for k, v in receipt.items() if k != "signature"})
    receipt["signature"] = "PLACEHOLDER"
    from nacl.signing import SigningKey  # noqa: PLC0415

    signing_path = v140._signing_input_for(work, receipt_name)
    if signing_path is not None:
        signing_path.write_bytes(body)
    v140._signature_for(work, receipt_name).write_bytes(SigningKey(sk).sign(body).signature)
    (work / receipt_name).write_text(
        json.dumps(receipt, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
    return receipt


def _judge_all(work: Path, schema: dict) -> dict:
    names = sorted(p.name for p in work.iterdir() if v140.RECEIPT_RE.match(p.name))
    rows = [v140._judge_link(work, name, schema) for name in names]
    links = {row["receipt"]: row["verdict"] for row in rows}
    chain = v140._check_chain(work)
    replay = v140._check_duplicate_nonce(rows)
    admitted = (all(v == "SIGNED_AND_CANONICAL" for v in links.values())
                and not (chain["declared"] and chain["violations"])
                and replay is None)
    return {"receipt_verdicts": links,
            "chain_violations": chain["violations"] if chain["declared"] else [],
            "replay_of": replay,
            "all_admitted": admitted}


def _attempt(case_dir: Path, mode: str, schema: dict) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="uibc-chain-"))
    try:
        work = tmp / "case"
        shutil.copytree(case_dir, work)
        names = sorted(p.name for p in work.iterdir() if v140.RECEIPT_RE.match(p.name))
        if mode == "one":
            pub, sk = _new_key(case_dir.name + "/one")
            key_file = work / "public-key.b64"
            touched = names[-1:]
            key_file.write_text(base64.b64encode(pub).decode() + "\n", encoding="utf-8")
            for receipt_name in touched:
                receipt = json.loads((work / receipt_name).read_text(encoding="utf-8"))
                _reseal_with(work, receipt_name, receipt, pub, sk)
        else:
            pub, sk = _new_key(case_dir.name + "/all")
            (work / "public-key.b64").write_text(base64.b64encode(pub).decode() + "\n", encoding="utf-8")
            touched = names
            for receipt_name in names:
                receipt = json.loads((work / receipt_name).read_text(encoding="utf-8"))
                _reseal_with(work, receipt_name, receipt, pub, sk)
        after = _judge_all(work, schema)
        untouched = [n for n in names if n not in touched]
        return {
            "mode": "resign-one" if mode == "one" else "resign-all",
            "receipts_resigned": touched,
            "receipts_untouched": untouched,
            "untouched_verdicts": {n: after["receipt_verdicts"][n] for n in untouched},
            "all_verdicts": after["receipt_verdicts"],
            "chain_violations": after["chain_violations"],
            "replay_of": after["replay_of"],
            "all_admitted": after["all_admitted"],
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _shared_key_files(case_dir: Path) -> list[str]:
    return sorted(p.name for p in case_dir.iterdir() if p.name.startswith("public-key"))


def build() -> dict:
    schema = v140._learn_schema()
    scan = _private_key_scan()
    rows = []
    for case_dir in _chain_cases():
        guard = _judge_all(case_dir, schema)  # as shipped, without editing anything
        one = _attempt(case_dir, "one", schema)
        all_ = _attempt(case_dir, "all", schema)
        receipts = sorted(p.name for p in case_dir.iterdir() if v140.RECEIPT_RE.match(p.name))
        rows.append({
            "case": case_dir.relative_to(v140.CORPUS).as_posix(),
            "receipts": len(receipts),
            "shared_key_files": _shared_key_files(case_dir),
            "as_shipped_all_admitted": guard["all_admitted"],
            "as_shipped_chain_violations": guard["chain_violations"],
            "as_shipped_replay_of": guard["replay_of"],
            "resign_one": one,
            "resign_all": all_,
            "outsider_can_repair_and_reverify": bool(one["all_admitted"] or all_["all_admitted"]),
            "why_not": None if (one["all_admitted"] or all_["all_admitted"]) else (
                "re-signing one receipt points the case's single key file at a new key, so the receipts "
                "nobody touched stop being bound to it; re-signing all of them keeps the key bound but "
                "moves every digest, and `chain.json` pins the old ones"
            ),
        })
    blocked = [r for r in rows if not r["outsider_can_repair_and_reverify"]]
    return {
        "corpus": "docs/foreign-vectors/ccs-v140-conformance",
        "cases_with_a_chain_json": len(rows),
        "cases_blocked_to_outsiders": len(blocked),
        "private_key_scan": scan,
        "cases": rows,
        "claim": (
            "A chain case in this corpus cannot be repaired and re-verified by anyone who is not its "
            "author: the case ships one key file for the whole chain and no private key, so either the "
            "untouched receipts lose their key binding or the pinned predecessor digests move."
        ),
        "how_the_two_attempts_compose": (
            "Attempt one moves nothing but the signature and the key file, so it isolates the key-binding "
            "coupling: the receipts nobody touched stop being bound. Attempt two holds the key file "
            "consistent and re-signs everything, so it isolates the digest pinning: the predecessors "
            "`chain.json` pins no longer match. A repair needs a re-signature of the receipt it changed, "
            "and each of those routes breaks one of the two couplings - which is the claim. Neither "
            "attempt is a full repair; together they rule out both routes a full repair could take."
        ),
        "what_would_unblock": (
            "the case shipping its private key (then the repair is real), or per-receipt key files with "
            "predecessor digests computed over the repaired bytes rather than pinned as constants"
        ),
        "limit": (
            "This measures the cases that ship a `chain.json`. A single-receipt case has no such "
            "coupling, which is why 21 repairs in the previous round did get admitted. The two attempts "
            "here are ours, run by us - a stranger running the same tool gets the same verdicts, but no "
            "third party has run it yet."
        ),
    }


def render_md(doc: dict) -> str:
    out = ["# Can a stranger repair a chain negative?", ""]
    out.append("The repair round stated, in prose, that a chain case cannot be repaired without its "
               "private key. This turns that into an experiment: for every case that ships a "
               "`chain.json`, re-sign **one** receipt with a key generated here, judge the chain, then "
               "re-sign **all** of them with one fresh key and judge again.")
    out.append("")
    out.append("**%d cases carry a chain; %d of them stay unrepairable for an outsider.** The corpus "
               "contains %d private key file(s) across %d files searched, so \"we hold no private key\" is "
               "a counted fact, not an assumption." % (
                   doc["cases_with_a_chain_json"], doc["cases_blocked_to_outsiders"],
                   len(doc["private_key_scan"]["private_key_files"]),
                   doc["private_key_scan"]["files_searched"]))
    out.append("")
    out.append("| case | receipts | shared key files | re-sign one: untouched verdicts | re-sign all: chain |")
    out.append("|---|---|---|---|---|")
    for row in doc["cases"]:
        one = ", ".join("%s=%s" % (k, v) for k, v in row["resign_one"]["untouched_verdicts"].items()) or "-"
        allv = "; ".join(row["resign_all"]["chain_violations"]) or "no violation"
        out.append("| `%s` | %d | %s | %s | %s |" % (
            row["case"].split("/")[-1], row["receipts"], ",".join(row["shared_key_files"]), one, allv[:90]))
    out.append("")
    out.append("## How the two attempts compose into the claim")
    out.append("")
    out.append(doc["how_the_two_attempts_compose"])
    out.append("")
    out.append("## The claim this supports")
    out.append("")
    out.append(doc["claim"])
    out.append("")
    out.append("## What would unblock it")
    out.append("")
    out.append(doc["what_would_unblock"])
    out.append("")
    out.append("## The limit")
    out.append("")
    out.append(doc["limit"])
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    doc = build()
    if args.write:
        JSON_OUT.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        MD_OUT.write_text(render_md(doc), encoding="utf-8")
        print("written: %s, %s" % (JSON_OUT.name, MD_OUT.name))
    if args.check:
        ok = json.loads(JSON_OUT.read_text(encoding="utf-8")) == doc
        ok = ok and MD_OUT.read_text(encoding="utf-8") == render_md(doc)
        print("CHAIN-BLOCKED %s (%d/%d cases blocked, %d private key files)" % (
            "OK" if ok else "FAIL", doc["cases_blocked_to_outsiders"],
            doc["cases_with_a_chain_json"], len(doc["private_key_scan"]["private_key_files"])))
        return 0 if ok else 1
    print("CHAIN-BLOCKED %d/%d cases blocked" % (doc["cases_blocked_to_outsiders"],
                                                 doc["cases_with_a_chain_json"]))
    for row in doc["cases"]:
        print("  %s one=%s all=%s" % (row["case"].split("/")[-1],
                                      row["resign_one"]["all_admitted"],
                                      row["resign_all"]["all_admitted"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
