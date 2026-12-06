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
"""AER-1 补充层：Unicode 承诺（Section 4）与链承约（Section 7.3）。

Unicode：对 payload_base64 解出的字节做 sha256，与向量声明值比较；
不得做任何归一化（NFC/NFD 视为不同字节串）。
承约：job_id 一致、final_entry_digest 等于末条重算摘要、entry_count 等于条目数、
      published_at 为合法 RFC3339。承约必须发布在链之外，链内自指一律非法。
"""
import base64
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

TS_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(\.\d{1,9})?(Z|[+-]\d{2}:\d{2})\Z")


class Reject(Exception):
    pass


def entry_digest(e, seq):
    close = e.get("close", False)
    obj = {
        "close": close,
        "id": e.get("id"),
        "job_id": e.get("job_id"),
        "output_hash": hashlib.sha256(base64.b64decode(e["canonical_bytes"], validate=True)).hexdigest(),
        "prev_digest": e.get("prev_digest"),
        "provenance_class": e.get("provenance_class"),
        "seq": seq,
        "tool": e.get("tool"),
    }
    return hashlib.sha256(json.dumps(obj, ensure_ascii=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def check_commitment(timeline, c):
    if not isinstance(timeline, list) or not timeline:
        raise Reject("时间线为空")
    if not isinstance(c, dict):
        raise Reject("承约缺失")
    last = timeline[-1]
    if c.get("job_id") != last.get("job_id"):
        raise Reject("承约 job_id 与时间线不符")
    n = c.get("entry_count", -1)
    # 第七次读错规范被向量打回：entry_count 必须是 JSON 整数类型，
    # 5.0 虽"整数值"仍判非法（向量 x-entry-count-float 期望 invalid）。
    if isinstance(n, bool) or not isinstance(n, int):
        raise Reject("entry_count 必须是整数类型（浮点即便值整也拒）")
    if int(n) != len(timeline):
        raise Reject("entry_count 不符")
    ts = c.get("published_at")
    m = TS_RE.match(ts or "")
    if not m:
        raise Reject("published_at 非 RFC3339")
    datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)),
             int(m.group(4)), int(m.group(5)), int(m.group(6)))
    d = entry_digest(last, len(timeline))
    if c.get("final_entry_digest") != d:
        raise Reject("final_entry_digest 与末条重算不符")
    return d


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\_xlgd_aer1\corpus")
    ok = tot = 0

    uf = root / "base" / "unicode-vectors.json"
    if uf.exists():
        d = json.loads(uf.read_text(encoding="utf-8"))
        print("== unicode-vectors")
        sub = 0
        for v in d["vectors"]:
            tot += 1
            raw = base64.b64decode(v["payload_base64"], validate=True)
            if "payload_utf8_hex" in v and raw.hex() != v["payload_utf8_hex"]:
                print("  ERR hex 不符", v["name"])
                continue
            got = hashlib.sha256(raw).hexdigest()
            is_match = (got == v["sha256"])
            want = v["expected"] == "match"
            good = is_match == want
            sub += good
            ok += good
            if not good:
                print("  MISMATCH %-26s want=%s got_match=%s" % (v["name"], v["expected"], is_match))
        print("  %d/%d" % (sub, len(d["vectors"])))

    cf = root / "base" / "commitment-vectors.json"
    if cf.exists():
        d = json.loads(cf.read_text(encoding="utf-8"))
        print("== commitment-vectors")
        sub = 0
        for v in d["vectors"]:
            tot += 1
            want = (v.get("expected_verdict") or "").lower()
            try:
                check_commitment(v["timeline"], v["commitment"])
                mine = "valid"
            except Exception as e:
                mine = "invalid"
            good = mine == want
            sub += good
            ok += good
            if not good:
                print("  MISMATCH %-28s want=%s mine=%s" % (v.get("name"), want, mine))
        print("  %d/%d" % (sub, len(d["vectors"])))

    print("== 合计 %d/%d" % (ok, tot))
    return 0 if ok == tot else 1


if __name__ == "__main__":
    sys.exit(main())
