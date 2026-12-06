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
"""AER-1 验证原型 v2：字段层 + 规范字节层。

规则来源：draft-zambo-aer1-26 Section 3（表 1、id/digest ABNF、时间戳）、Section 4、Section 5、Section 6 步骤 1-4。
不使用语料向量里的 "rejected_by" 字段（那是答案键，用了就等于抄答案）。

已实现：id、receipt_schema_version、created_at、tool、provenance_class、verification_status、
        canonical_bytes（base64 规范拼写 / UTF-8 / JSON 对象）、output_hash、metadata_hash（0.4+）、input_hash。
未实现：metadata 块复算（3.1）、execution_context（3.2）、chain（7）、workflow/Merkle（8）、anchoring（10）。
"""
import base64
import binascii
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")
NIL_UUID = "00000000-0000-0000-0000-000000000000"
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}\Z")
TS_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(\.\d{1,9})?(Z|[+-]\d{2}:\d{2})\Z")
VER_RE = re.compile(r"^\d+(\.\d+)*\Z")
CLASSES = ("OBSERVED VIA GATEWAY", "LOGGED BY AGENT")


class Reject(Exception):
    pass


def b64_strict(s):
    if not isinstance(s, str) or not s:
        raise Reject("canonical_bytes 缺失")
    if len(s) % 4:
        raise Reject("base64 长度非 4 的倍数")
    try:
        raw = base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError) as e:
        raise Reject("base64 非法: %s" % e)
    if base64.b64encode(raw).decode() != s:
        raise Reject("base64 非规范拼写")
    return raw


def dup_guard(pairs):
    seen = set()
    for k, _ in pairs:
        if k in seen:
            raise Reject("重复成员名: %s" % k)
        seen.add(k)
    return dict(pairs)


def check_id(doc):
    v = doc.get("id")
    if not isinstance(v, str) or not UUID_RE.match(v):
        raise Reject("id 不是小写 UUID 形状")
    if v == NIL_UUID:
        raise Reject("id 为 nil UUID")


def check_version(doc):
    v = doc.get("receipt_schema_version")
    if not isinstance(v, str) or not VER_RE.match(v):
        raise Reject("receipt_schema_version 缺失或非数字点分")
    return tuple(int(x) for x in v.split("."))


def check_created_at(doc):
    # RFC3339 允许数值偏移（+14:00 为合法极值）；legacy 记录用 timestamp 承载同一语义
    v = doc.get("created_at", doc.get("timestamp"))
    if not isinstance(v, str):
        raise Reject("created_at 缺失")
    m = TS_RE.match(v)
    if not m:
        raise Reject("created_at 非 RFC3339 形式")
    y, mo, d, hh, mm, ss = (int(m.group(i)) for i in range(1, 7))
    if ss == 60:
        raise Reject("created_at 为闰秒（秒=60）")
    if m.group(8) != "Z":
        oh = int(m.group(8)[1:3])
        om = int(m.group(8)[4:6])
        if oh > 14 or om > 59:
            raise Reject("时区偏移超出合法范围")
    try:
        datetime(y, mo, d, hh, mm, ss)
    except ValueError:
        raise Reject("created_at 不是真实日历时间")


def check_tool(doc):
    t = doc.get("tool")
    if isinstance(t, str):
        # legacy 形态：tool 为字符串，结构在 tool_context
        t = doc.get("tool_context")
    if not isinstance(t, dict):
        raise Reject("tool 不是对象")
    for k in ("name", "version", "scope"):
        if not isinstance(t.get(k), str) or t.get(k) == "":
            raise Reject("tool.%s 缺失或空" % k)


def check_provenance(doc):
    v = doc.get("provenance_class")
    if not isinstance(v, str) or not v:
        raise Reject("provenance_class 缺失")
    if any(ord(c) < 0x20 or ord(c) == 0x7F for c in v):
        raise Reject("provenance_class 含控制字符")
    if v in CLASSES:
        return
    if v.startswith("EXECUTED BY ") and len(v) > len("EXECUTED BY "):
        return
    raise Reject("provenance_class 不是已知类别")


def check_status(doc):
    # 注意：合格的回执不要求状态为 verified——legacy-real-2 是 not_verified 但结构合法。
    # 验证者的职责是照实报告状态，不是把未验证记录当不合格丢掉。
    v = doc.get("verification_status")
    if v not in ("verified", "not_verified"):
        raise Reject("verification_status 不是允许值")


def check_payload(doc):
    raw = b64_strict(doc.get("canonical_bytes"))
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise Reject("规范字节非 UTF-8: %s" % e)
    if text.endswith("\n") or text.endswith("\r"):
        raise Reject("规范字节含尾部换行")
    try:
        obj = json.loads(text, object_pairs_hook=dup_guard)
    except Reject:
        raise
    except Exception as e:
        raise Reject("规范字节不是合法 JSON: %s" % e)
    if not isinstance(obj, dict):
        raise Reject("规范字节不是 JSON 对象")
    committed_ver = obj.get("receipt_schema_version")
    if committed_ver is not None:
        outer = doc.get("receipt_schema_version")
        if committed_ver != outer:
            raise Reject("外层与已承诺的 receipt_schema_version 不一致（版本降级/篡改）")
    return raw, obj


def check_digests(doc, raw, ver):
    h = doc.get("output_hash")
    if not isinstance(h, str) or not DIGEST_RE.match(h):
        raise Reject("output_hash 缺失或非 sha256 小写 64 位")
    if "sha256:" + hashlib.sha256(raw).hexdigest() != h:
        raise Reject("output_hash 与规范字节不匹配")
    if "metadata_hash" in doc:
        m = doc["metadata_hash"]
        if not isinstance(m, str) or not DIGEST_RE.match(m):
            raise Reject("metadata_hash 格式不符")
    elif ver >= (0, 4):
        raise Reject("版本 >= 0.4 但缺 metadata_hash")


def check_input_hash(doc, obj):
    if "input_hash" not in doc:
        return
    ih = doc["input_hash"]
    if not isinstance(ih, str) or not DIGEST_RE.match(ih):
        raise Reject("input_hash 格式不符")
    inputs = obj.get("inputs")
    if inputs is None:
        inputs = doc.get("inputs")
    if inputs is None:
        raise Reject("input_hash 存在但无可复算的 inputs")
    canon = json.dumps(inputs, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")
    if "sha256:" + hashlib.sha256(canon).hexdigest() != ih:
        raise Reject("input_hash 与输入不一致")


def verify(doc):
    if not isinstance(doc, dict):
        raise Reject("非对象")
    check_id(doc)
    ver = check_version(doc)
    check_created_at(doc)
    check_tool(doc)
    check_provenance(doc)
    check_status(doc)
    raw, obj = check_payload(doc)
    check_digests(doc, raw, ver)
    check_input_hash(doc, obj)
    return "ok"


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\_xlgd_aer1\corpus")
    valid, invalid = [], []
    for p in sorted(root.rglob("*.json")):
        rel = p.relative_to(root).as_posix()
        if "/valid/" in rel:
            valid.append(p)
        elif "/invalid/" in rel:
            invalid.append(p)

    print("=== valid（应通过）===")
    vok = 0
    for p in valid:
        try:
            verify(json.loads(p.read_text(encoding="utf-8"), object_pairs_hook=dup_guard))
            vok += 1
        except Exception as e:
            print("  FAIL %-46s %s" % (p.name, e))
    print("  valid: %d/%d" % (vok, len(valid)))

    print("=== invalid（应被拒）===")
    caught, missed = 0, []
    for p in invalid:
        try:
            verify(json.loads(p.read_text(encoding="utf-8"), object_pairs_hook=dup_guard))
            missed.append(p.name)
        except Exception:
            caught += 1
    print("  invalid: %d/%d 被拒" % (caught, len(invalid)))
    for n in missed:
        print("    未拦: " + n)
    print("=== 汇总 ===")
    print("  valid %d/%d, invalid %d/%d" % (vok, len(valid), caught, len(invalid)))
    return 0 if vok == len(valid) else 1


if __name__ == "__main__":
    sys.exit(main())
