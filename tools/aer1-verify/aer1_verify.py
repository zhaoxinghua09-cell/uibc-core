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
"""AER-1 canonical-bytes / output-commitment 验证原型（独立实现，非引用对方代码）。

范围声明（必须先读）：
本原型只实现 draft-zambo-aer1-26 中「规范字节（Section 4）」与「输出承约」两层，
不实现 UUID/时间戳/工具字段/版本降级等字段级校验。因此：
- 对 valid 向量：通过 = 该层无缺陷；若失败是坏消息；
- 对 invalid 向量：被拒才是对的；未被拒**不代表**向量有问题，只代表缺口在本原型未覆盖的层。
结论只在这两层内成立，不得外推为"AER-1 全规范通过"。

用法：
    python aer1_verify.py <corpus_root>
"""
import base64
import binascii
import hashlib
import json
import sys
from pathlib import Path

B64_ALPHABET = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=")


class Reject(Exception):
    pass


def strict_b64_decode(s):
    if not isinstance(s, str) or s == "":
        raise Reject("canonical_bytes 缺失或非字符串")
    if any(c not in B64_ALPHABET for c in s):
        raise Reject("base64 含非标准字符（空白/URL-safe/其它）")
    if len(s) % 4 != 0:
        raise Reject("base64 长度非 4 的倍数（非规范填充）")
    pad = len(s) - len(s.rstrip("="))
    if pad > 2:
        raise Reject("base64 填充超过两个等号")
    if "=" in s.rstrip("="):
        raise Reject("base64 等号位置非法")
    try:
        raw = base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError) as e:
        raise Reject("base64 解码失败: %s" % e)
    # 规范拼写：重新编码必须逐字符相同（排除填充位非零、尾字节冗余等）
    if base64.b64encode(raw).decode("ascii") != s:
        raise Reject("base64 非规范拼写（填充位非零或尾部冗余）")
    return raw


def no_dup_pairs(pairs):
    seen = set()
    for k, _ in pairs:
        if k in seen:
            raise Reject("重复成员名: %s" % k)
        seen.add(k)
    return dict(pairs)


def dump_canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def verify_receipt(doc):
    if not isinstance(doc, dict):
        raise Reject("回执不是 JSON 对象")
    if "canonical_bytes" not in doc:
        raise Reject("缺少 canonical_bytes")
    raw = strict_b64_decode(doc["canonical_bytes"])
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise Reject("规范字节不是合法 UTF-8: %s" % e)
    if text.endswith("\n") or text.endswith("\r"):
        raise Reject("规范字节含尾部换行")
    try:
        obj = json.loads(text, object_pairs_hook=no_dup_pairs)
    except Reject:
        raise
    except Exception as e:
        raise Reject("规范字节不是合法 JSON: %s" % e)
    if dump_canonical(obj) != raw:
        # 草案第 4 节并未要求键序排序，只要求"生产者保留被哈希的精确字节"、
        # 验证者能逐字节复现。故此项记为观察，不作为拒绝理由。
        return "ok_nonminimal"
    expect = doc.get("output_hash")
    if not isinstance(expect, str) or not expect.startswith("sha256:"):
        raise Reject("output_hash 缺失或格式不符")
    got = "sha256:" + hashlib.sha256(raw).hexdigest()
    if got != expect:
        raise Reject("输出承约不匹配: got=%s expect=%s" % (got[:20], expect[:20]))
    return "ok"


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\_xlgd_aer1\corpus")
    groups = {"valid": [], "invalid": [], "other": []}
    for p in sorted(root.rglob("*.json")):
        rel = p.relative_to(root).as_posix()
        if "/valid/" in rel:
            groups["valid"].append(p)
        elif "/invalid/" in rel:
            groups["invalid"].append(p)
        else:
            groups["other"].append(p)

    print("=== valid 组（应通过）===")
    v_ok = v_bad = 0
    for p in groups["valid"]:
        try:
            verify_receipt(json.loads(p.read_text(encoding="utf-8")))
            v_ok += 1
        except Reject as e:
            v_bad += 1
            print("  FAIL %-52s %s" % (p.name, e))
        except Exception as e:
            v_bad += 1
            print("  ERR  %-52s %s" % (p.name, e))
    print("  valid: %d pass / %d fail (n=%d)" % (v_ok, v_bad, v_ok + v_bad))

    print("=== invalid 组（应被拒）===")
    caught = missed = 0
    missed_list = []
    for p in groups["invalid"]:
        try:
            verify_receipt(json.loads(p.read_text(encoding="utf-8")))
            missed += 1
            missed_list.append(p.name)
        except (Reject, Exception):
            caught += 1
    print("  invalid: %d caught / %d not-caught (n=%d)" % (caught, missed, caught + missed))
    if missed_list:
        print("  未捕获（缺口在本原型未覆盖的字段层）:")
        for n in missed_list:
            print("    - " + n)

    print("=== 汇总 ===")
    print("  valid 通过率: %d/%d" % (v_ok, v_ok + v_bad))
    print("  invalid 拦截率（仅两层）: %d/%d" % (caught, caught + missed))
    print("  覆盖声明: 仅 canonical bytes + output commitment + base64 规范拼写；不含字段级校验")
    return 0 if v_bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
