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
"""AER-1 最后 7 条：anchored/（6 条，逐条按回执层应为 valid，
锚定缺陷由 aer1_idanchor.py 的锚定层单独判）与 invalid-profile/（1 条）。

用途：把 143 条向量的覆盖补到 143/143（其中 1 条已知 GAP）。
"""
import glob
import importlib.util
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("v2", HERE / "aer1_verify_v2.py")
v2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v2)


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\_xlgd_aer1\corpus")
    ok = tot = 0
    gap = []

    d = root / "base" / "test-vectors" / "anchored"
    print("== anchored（回执层应 valid，锚定层另判）")
    sub = 0
    files = sorted(glob.glob(str(d / "*.json")))
    for p in files:
        tot += 1
        doc = json.loads(Path(p).read_text(encoding="utf-8"))
        try:
            v2.verify(doc)
            got = "valid"
        except Exception as e:
            got = "invalid(%s)" % type(e).__name__
        good = got == "valid"
        sub += good
        ok += good
        if not good:
            print("  MISMATCH %-34s got=%s" % (os.path.basename(p), got))
    print("  %d/%d" % (sub, len(files)))

    d = root / "base" / "test-vectors" / "invalid-profile"
    print("== invalid-profile（应 invalid）")
    files = sorted(glob.glob(str(d / "*.json")))
    sub = 0
    for p in files:
        tot += 1
        doc = json.loads(Path(p).read_text(encoding="utf-8"))
        try:
            v2.verify(doc)
            got = "valid"
        except Exception:
            got = "invalid"
        good = got == "invalid"
        sub += good
        ok += good
        if not good:
            gap.append(os.path.basename(p))
            print("  GAP %-34s 期望 invalid，实得 valid（未在草案中定位到判定条款）" % os.path.basename(p))
    print("  %d/%d" % (sub, len(files)))

    print("== 合计 %d/%d，GAP %d %s" % (ok, tot, len(gap), gap))
    return 0


if __name__ == "__main__":
    sys.exit(main())
