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
"""AER-1 Merkle / 工作流验证（Section 8.1 / 8.2）。

两种叶构造：
- receipt-id-v0：leaf = sha256(UTF-8 bytes of receipt_id)
- seq-output-v1：leaf = sha256(f"{seq}:{output_hash_bare_hex}")
树：相邻两两 sha256(left32||right32)，奇数层复制末节点；单步时叶即根。
工作流校验：seq 从 1 连续、receipt_id 不重复、根重算一致。
"""
import hashlib
import json
import sys
from pathlib import Path


class Reject(Exception):
    pass


def h(b):
    return hashlib.sha256(b).digest()


def root_from_leaves(leaves):
    if not leaves:
        # 空输入的根按 sha256("") 定义（语料 empty 向量的期望值即 e3b0c442…）
        return hashlib.sha256(b"").hexdigest()
    level = list(leaves)
    while len(level) > 1:
        if len(level) % 2:
            level = level + [level[-1]]
        level = [h(level[i] + level[i + 1]) for i in range(0, len(level), 2)]
    return level[0].hex()


def leaf_v0(rid):
    return h(rid.encode("utf-8"))


def leaf_v1(seq, out_hash):
    oh = out_hash[7:] if out_hash.startswith("sha256:") else out_hash
    return h(("%d:%s" % (seq, oh)).encode("utf-8"))


def workflow_root(steps, version):
    if version == "seq-output-v1":
        return root_from_leaves([leaf_v1(s["seq"], s["output_hash"]) for s in steps])
    return root_from_leaves([leaf_v0(s["receipt_id"]) for s in steps])


def check_workflow(steps, version, expected_root):
    if not steps:
        raise Reject("steps 为空")
    seqs = [s.get("seq") for s in steps]
    if seqs != list(range(1, len(seqs) + 1)):
        raise Reject("seq 非从 1 连续")
    ids = [s.get("receipt_id") for s in steps]
    if len(set(ids)) != len(ids):
        raise Reject("steps 中 receipt_id 重复（8.2 步骤 3 的碰撞类）")
    got = workflow_root(steps, version)
    if got != expected_root:
        raise Reject("merkle_root 不符: got=%s" % got[:16])
    return got


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\_xlgd_aer1\corpus")
    ok = tot = 0

    mf = root / "base" / "merkle-vectors.json"
    if mf.exists():
        d = json.loads(mf.read_text(encoding="utf-8"))
        print("== merkle-vectors（receipt-id-v0，按字典序叶序）")
        for v in d["vectors"]:
            tot += 1
            want = (v.get("expected_workflow_verdict") or "").lower()
            try:
                ids = v.get("receipt_ids")
                if ids is None:
                    # 该向量给的是已算好的 leaves：或为 hex 串，或为 {seq, preimage}
                    raw = v["leaves"]
                    if raw and isinstance(raw[0], dict):
                        leaves = [h(x["preimage"].encode("utf-8")) for x in raw]
                    else:
                        leaves = [bytes.fromhex(x) for x in raw]
                    got = root_from_leaves(leaves)
                else:
                    leaves = [leaf_v0(x) for x in ids]
                    got = root_from_leaves(leaves)
                exp = v["expected_root"]
                root_ok = (got == exp)
                if v.get("must_not_equal"):
                    root_ok = root_ok and (got != v["must_not_equal"])
                dupe = bool(ids) and len(set(ids)) != len(ids)
                if want:
                    mine = "invalid" if dupe else ("valid" if root_ok else "root-mismatch")
                    good = mine == want
                else:
                    mine = "root-match" if root_ok else "root-mismatch"
                    good = root_ok
                ok += good
                if not good:
                    print("  MISMATCH %-34s want=%s mine=%s root_ok=%s dupe=%s" %
                          (v["name"], want or "(仅根)", mine, root_ok, dupe))
            except Exception as e:
                print("  ERR", v.get("name"), e)
        print("  %d/%d" % (ok, tot))

    wf = root / "workflow-merkle-seq-output-v1.json"
    if wf.exists():
        d = json.loads(wf.read_text(encoding="utf-8"))
        vs = d.get("vectors", [d]) if isinstance(d, dict) else d
        print("== workflow-merkle-seq-output-v1")
        sub_ok = 0
        for v in vs:
            tot += 1
            want = (v.get("expected_verdict") or "").lower()
            ver = v.get("merkle_version") or "receipt-id-v0"
            try:
                check_workflow(v["steps"], ver, v["merkle_root"])
                mine = "valid"
            except Reject as e:
                mine = "invalid"
            good = mine == want
            sub_ok += good
            ok += good
            if not good:
                print("  MISMATCH %-34s want=%s mine=%s" % (v.get("name"), want, mine))
        print("  %d/%d" % (sub_ok, len(vs)))

    print("== 合计 %d/%d" % (ok, tot))
    return 0 if ok == tot else 1


if __name__ == "__main__":
    sys.exit(main())
