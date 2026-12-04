#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LGD-Eval：第二实现交叉验证（不是组织级独立评测）。

为什么要有这一步：同一个作者写的验证器和被测物，本质上是一份意见的两次复述。
所以这里用 `independent_verifier/iverify.py`（不导入 uibc_core.verify 的任何逻辑，
自带 JCS 与 Ed25519 实现）对同一批包独立出裁决，逐包比对。

**边界声明（必须与结论一起引用）**：两套实现出自同一仓库、同一作者，
只做到"代码路径不共用"，做不到"利益隔离"。真正的独立评测需要第三方持钥复跑，
本脚本不声称替代它。因此本脚本的输出只能证明"实现间一致"，不能证明"结论正确"。

用法： python tools/lgd_eval.py
产出： tools/out/lgd_eval_result.json

**报告必须能回答"评的是哪一版"。** 2026-12-04 之前这份 JSON 只有 rows 和一致率，
没有版本、没有提交、没有 inputs 的摘要，所以它无法回答"这 8 个包里被测的是哪个
uibc-core"。一个只有结论没有指向的报告，读者只能相信它或不信它，没法核对。
meta.provenance 补的就是这个指向；取不到提交时写明原因，不留空字段冒充已记录。
"""
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "independent_verifier"))
sys.path.insert(0, ROOT)

from iverify import independent_verify              # noqa: E402
from uibc_core.verify import verify                 # noqa: E402

OUT = os.path.join(ROOT, "tools", "out")


def packages(base):
    for name in sorted(os.listdir(base)):
        d = os.path.join(base, name)
        if os.path.isdir(d) and os.path.isfile(os.path.join(d, "manifest.json")):
            yield name, d


def declared_version():
    """pyproject 是发布时的版本来源；安装态下 importlib.metadata 可能比树新/旧。"""
    try:
        txt = open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8").read()
        m = re.search(r'^version\s*=\s*"([^"]+)"', txt, re.M)
        return m.group(1) if m else None
    except OSError:
        return None


def git_state():
    """提交与工作树状态。dirty=True 表示被评的源码不等于那个提交，读者必须知道。"""
    out = {"git_commit": None, "git_dirty": None}
    try:
        c = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=20)
        if c.returncode == 0:
            out["git_commit"] = c.stdout.strip()
        else:
            out["git_commit_reason"] = (c.stderr or "").strip()[:200] or "git rev-parse failed"
        s = subprocess.run(["git", "-C", ROOT, "status", "--porcelain"],
                           capture_output=True, text=True, timeout=20)
        if s.returncode == 0:
            out["git_dirty"] = bool(s.stdout.strip())
    except Exception as e:  # noqa: BLE001 - 取不到就写明，不猜
        out["git_commit_reason"] = "%s: %s" % (type(e).__name__, e)
    return out


def manifest_digests(rows_dirs):
    """每个包的 manifest.json 摘要：报告指向字节，不只是指向名字。"""
    d = {}
    for name, path in rows_dirs:
        p = os.path.join(path, "manifest.json")
        with open(p, "rb") as f:
            d[name] = hashlib.sha256(f.read()).hexdigest()
    return d


def main():
    fx = os.path.join(ROOT, "fixtures")
    rows = []
    seen = []
    for name, d in packages(fx):
        seen.append((name, d))
        a = verify(d)
        b = independent_verify(d)
        ra, rb = a.get("result"), b.get("result")
        rows.append({"package": name, "uibc_core": ra, "independent": rb,
                     "agree": ra == rb,
                     "a_detail": [c["id"] + ":" + c["result"] for c in a.get("checks", [])
                                  if c["result"] != "PASS"][:6],
                     "b_detail": [k + ":" + str(v) for k, v in (b.get("checks") or {}).items()
                                  if str(v) != "PASS"][:6]})

    total = len(rows)
    agree = sum(1 for r in rows if r["agree"])
    prov = {"uibc_core_version": declared_version()}
    prov.update(git_state())
    prov["input_manifests_sha256"] = manifest_digests(seen)
    doc = {
        "meta": {
            "what_this_is": "two-implementation cross-check, NOT an organization-level "
                            "independent evaluation",
            "boundary": "both implementations live in the same repository and share an "
                        "author; only the code paths are separate.利益隔离未成立。",
            "packages": total, "agree": agree,
            "agreement_rate": round(agree / total, 3) if total else None,
            # 报告的指向：哪一版、哪个提交、哪棵树（dirty 与否）、哪些 manifest 字节。
            # 缺任何一项，读者就只能相信这份 report 而不能核它。
            "provenance": prov,
        },
        "rows": rows,
    }
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, "lgd_eval_result.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)

    for r in rows:
        mark = "==" if r["agree"] else "!!"
        print("%-28s %-14s %-14s %s" % (r["package"], r["uibc_core"], r["independent"], mark))
    print("\n一致 %d/%d" % (agree, total))
    print("evaluated: uibc-core %s @ %s dirty=%s, %d manifests"
          % (prov.get("uibc_core_version"), (prov.get("git_commit") or "unknown")[:12],
             prov.get("git_dirty"), len(prov["input_manifests_sha256"])))
    print("RESULT_JSON=" + p)


if __name__ == "__main__":
    main()
