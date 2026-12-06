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
"""AER-1 链验证原型（Section 7.1 / 7.2）。

规则实现：
- entry digest = sha256(UTF-8 of JSON object, 成员按码点排序, 无空白, ensure_ascii=True)
  成员固定为 close, id, job_id, output_hash, prev_digest, provenance_class, seq, tool
- output_hash = sha256(base64decode(canonical_bytes)).hexdigest()（小写 hex，无前缀）
- genesis: 首条 prev_digest 为 64 个 '0'
- seq 从 1 起逐条 +1
- 同一 job_id
- close 仅允许出现在末条且必须为 true
- 链接：后续 entry 的 prev_digest == 前一条重算 digest（禁止只信存档值）
"""
import base64
import binascii
import hashlib
import json
import sys
from pathlib import Path

ZERO = "0" * 64
ORDER = ["close", "id", "job_id", "output_hash", "prev_digest", "provenance_class", "seq", "tool"]


class Reject(Exception):
    pass


def _b64(s):
    try:
        return base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError) as e:
        raise Reject("canonical_bytes base64 非法: %s" % e)


def entry_digest(e, default_seq=None):
    seq = e.get("seq", default_seq)
    if isinstance(seq, bool) or seq is None or not isinstance(seq, (int, float)):
        raise Reject("seq 非数字")
    if isinstance(seq, float):
        if not seq.is_integer():
            raise Reject("seq 非整数")
        seq = int(seq)
    else:
        seq = int(seq)
    close = e.get("close", False)
    if not isinstance(close, bool):
        raise Reject("close 非布尔")
    obj = {
        "close": close,
        "id": e.get("id"),
        "job_id": e.get("job_id"),
        "output_hash": hashlib.sha256(_b64(e.get("canonical_bytes"))).hexdigest(),
        "prev_digest": e.get("prev_digest"),
        "provenance_class": e.get("provenance_class"),
        "seq": seq,
        "tool": e.get("tool"),
    }
    for k in ("id", "job_id", "prev_digest", "provenance_class", "tool"):
        if not isinstance(obj[k], str) or obj[k] == "":
            raise Reject("%s 缺失或空" % k)
    body = json.dumps(obj, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def verify_chain(timeline, ctor="auto"):
    """ctor: '07' 为 Section 7.1 构造；'06' 为仅覆盖规范字节的旧构造；'auto' 自动判定。

    规范要求（7.4）：-06 与 -07 必须区分，在 -06 下成立的时间线不得报告为在 -07 下成立。
    """
    if not isinstance(timeline, list) or not timeline:
        raise Reject("时间线为空或非数组")
    if ctor == "auto":
        try:
            verify_chain(timeline, "07")
            return "07"
        except Reject:
            verify_chain(timeline, "06")
            return "06"
    digests = []
    job = None
    for i, e in enumerate(timeline):
        if not isinstance(e, dict):
            raise Reject("条目非对象")
        if i == 0:
            if e.get("prev_digest") != ZERO:
                raise Reject("首条 prev_digest 非零摘要")
            if e.get("seq") is not None and int(e["seq"]) != 1:
                raise Reject("首条 seq 非 1")
        else:
            if e.get("seq") is not None and int(e["seq"]) != int(timeline[i - 1].get("seq", i)) + 1:
                raise Reject("seq 不连续")
        if ctor == "07":
            if job is None:
                job = e.get("job_id")
            elif e.get("job_id") != job:
                raise Reject("一条时间线混入不同 job_id")
            d = entry_digest(e, default_seq=i + 1)
        else:
            d = hashlib.sha256(_b64(e.get("canonical_bytes"))).hexdigest()
        digests.append(d)
        if i > 0 and e.get("prev_digest") != digests[i - 1]:
            raise Reject("链接断裂（prev_digest 与重算摘要不符）")
        if e.get("close") is True and i != len(timeline) - 1:
            raise Reject("非末条出现 close=true")
    if timeline[-1].get("close") is not True:
        raise Reject("末条未闭合（close≠true）")
    return ctor


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\_xlgd_aer1\corpus")
    files = [root / "base" / "chain-vectors.json", root / "base" / "chain-vectors-v07.json"]
    total = passed = 0
    for f in files:
        if not f.exists():
            print("MISSING", f)
            continue
        # 构造由语料位置决定：chain-vectors.json 是 -06；chain-vectors-v07.json 要求 -07。
        # 规范 7.4：-06 下成立的时间线不得报告为 -07 下成立，故 v07 文件不容回退。
        ctor = "06" if f.name == "chain-vectors.json" else "07"
        d = json.loads(f.read_text(encoding="utf-8"))
        for v in d.get("vectors", []):
            total += 1
            expect = (v.get("expected_verdict") or "").lower()
            try:
                verify_chain(v["timeline"], ctor)
                got = "valid"
            except Reject as e:
                got = "invalid:" + str(e)
            except Exception as e:
                got = "invalid:" + repr(e)
            ok = got.startswith(expect) if expect else False
            passed += ok
            if not ok:
                print("  MISMATCH %-28s expect=%s got=%s" % (v.get("name"), expect, got))
    print("chain vectors: %d/%d 与期望一致" % (passed, total))
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
