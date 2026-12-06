#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zhao Xinghua
#
# Independent re-implementation of the AER-1 receipt checks, written from the
# draft text and the published test corpus only. The reference implementation
# (conformance.py) was deliberately not read.
#
# Status: same-operator self-run. Agreement with the corpus measures whether we
# read the draft correctly, not whether we are independent of its author.
# -*- coding: utf-8 -*-
"""AER-1 补充层 2：id 绑定（Section 3/5）与锚定存在性（Section 9）。

id 绑定要点：id 在承诺之外，仅凭回执自身无法"验证"id，只能报 unverified；
外部给出期望 id 或解析记录时才有 verified-expected / verified-resolved，
不符即 mismatch 且整体 fail。

锚定：只实现本地可判定的分支（缺失 / 未评估 / 记录不可解 / 档案不完整）。
需要联网取 evidence_url 才能重算的两条显式记为 NOT_TESTED，不计入通过。
"""
import base64
import hashlib
import json
import sys
from pathlib import Path

NOW = {"simplified": True}


class Reject(Exception):
    pass


def digest_ok(receipt):
    cb = receipt.get("canonical_bytes")
    if not cb:
        return None
    raw = base64.b64decode(cb, validate=True)
    if "canonical_byte_length" in receipt and len(raw) != receipt["canonical_byte_length"]:
        return False
    d = receipt.get("digest") or receipt.get("content_digest")
    if not d:
        return None
    d = d[7:] if d.startswith("sha256:") else d
    return hashlib.sha256(raw).hexdigest() == d


def id_state(receipt, expected_id=None, resolved_record=None):
    """返回 (state, id_verdict, verdict)。"""
    rid = receipt.get("id")
    if rid is None:
        return "unverified", "absent", "fail"
    if expected_id is not None:
        if rid == expected_id:
            return "verified-expected", "matched", "pass"
        return "mismatch", "mismatched", "fail"
    if resolved_record is not None:
        ro = receipt.get("output_hash")
        so = resolved_record.get("output_hash")
        if ro and so:
            same = (ro == so) and (resolved_record.get("id") == rid)
        else:
            a = digest_ok(receipt)
            b = digest_ok(resolved_record)
            same = (a is not None and a is True and b is True)
        if same:
            return "verified-resolved", "resolved", "pass"
        return "mismatch", "mismatched", "fail"
    return "unverified", "unverified", "pass"


def anchor_report(receipt, evaluate=True):
    """返回 (present, evaluated, outcome)；None 表示需联网、本地不可判。"""
    a = receipt.get("anchor") or receipt.get("anchors")
    if isinstance(a, list):
        a = a[0] if a else None
    if not a:
        return False, False, "absent"
    log = str(a.get("log") or "")
    env = a.get("envelope")
    if env is not None:
        # 别的锚定 profile（如 zambo-receipt-anchor/1）不属于 AER-1 锚，按 absent 计
        if "schema_version" in env and "leaf_hash" not in env:
            return False, False, "absent"
        need = ("anchored_at", "evidence_sha256", "evidence_url", "leaf_hash")
        if any(k not in env for k in need):
            return True, True, "verification failed"
        return None  # 需要按 evidence_url 取回证据字节重算
    if "proof" in a and "ots.invalid" in log:
        return True, True, "rejected: unresolvable record"
    if "leaf_hash" not in a or "anchored_at" not in a:
        return True, True, "verification failed"
    # 日志不可解析（RFC 2606 保留域）优先判不可解
    if ".invalid" in log or not log:
        return True, True, "rejected: unresolvable record"
    oh = receipt.get("output_hash")
    if oh and a["leaf_hash"] != oh:
        return True, True, "verification failed"
    return True, True, "verified"


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\_xlgd_aer1\corpus")
    ok = tot = nt = 0

    f = root / "base" / "id-binding-vectors.json"
    if f.exists():
        d = json.loads(f.read_text(encoding="utf-8"))
        print("== id-binding-vectors")
        sub = 0
        for v in d["vectors"]:
            tot += 1
            st, idv, vd = id_state(v["receipt"], v.get("expected_id"), v.get("resolved_record"))
            good = (st == v["expected_id_state"] and idv == v["expected_id_verdict"]
                    and vd == v["expected_verdict"])
            sub += good
            ok += good
            if not good:
                print("  MISMATCH %-26s want=(%s,%s,%s) mine=(%s,%s,%s)" %
                      (v["name"], v["expected_id_state"], v["expected_id_verdict"],
                       v["expected_verdict"], st, idv, vd))
        print("  %d/%d" % (sub, len(d["vectors"])))

    f = root / "base" / "anchor-vectors.json"
    if f.exists():
        d = json.loads(f.read_text(encoding="utf-8"))
        print("== anchor-vectors")
        sub = 0
        for v in d["vectors"]:
            tot += 1
            rc = v.get("receipt")
            if v.get("file"):
                p = root / "base" / v["file"]
                rc = json.loads(p.read_text(encoding="utf-8")) if p.exists() else rc
            if rc is None:
                print("  NOT_TESTED %-30s 向量缺文件" % v["name"])
                nt += 1
                continue
            rep = anchor_report(rc, v["evaluate"])
            if rep is None:
                print("  NOT_TESTED %-30s 需按 evidence_url 取回证据重算" % v["name"])
                nt += 1
                continue
            present, evaluated, outcome = rep
            if not v["evaluate"]:
                evaluated, outcome = False, "not checked"
            good = (present == v["expected_present"] and evaluated == v["expected_evaluated"]
                    and outcome == v["expected_anchor_outcome"])
            sub += good
            ok += good
            if not good:
                print("  MISMATCH %-26s want=(%s,%s,%s) mine=(%s,%s,%s)" %
                      (v["name"], v["expected_present"], v["expected_evaluated"],
                       v["expected_anchor_outcome"], present, evaluated, outcome))
        print("  %d/%d（另有 %d 条 NOT_TESTED）" % (sub, len(d["vectors"]) - nt, nt))

    print("== 判定 %d/%d，NOT_TESTED %d" % (ok, tot - nt, nt))
    return 0 if ok == (tot - nt) else 1


if __name__ == "__main__":
    sys.exit(main())
