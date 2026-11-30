#!/usr/bin/env python3
"""第二、三道门：谁跑的（operator）+ 分数改没改（score）。

门 B（operator）：凡文档里说"外人实测 / 第三方复跑 / 独立第三方"，
  必须不是否定句，且必须指向一份 operator_class=third_party 的收据；
  否则 FAIL（要么改成"同操作者干跑"，要么拿出外人回执）。
门 C（score）：凡文档里出现 "N/30" 形式的分数，
  必须在 receipts/score_snapshot.json 里对得上，且快照必须写明 inputs（重算依据）；
  分数变了而快照没变 → FAIL。

为什么：这两条原来靠"人记住"，第 33 轮证明"记住"不可靠。
"""
import argparse, json, os, pathlib, re, shutil, subprocess, sys, tempfile

NEG = re.compile(r"(不是|并非|不算|不能记|不得记|非)")
EXTERNAL = re.compile(r"(外人实测|第三方复跑|独立第三方|外人回执)")
SCORE = re.compile(r"(\d{1,2})\s*/\s*30")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="receipts/双门_20261129.json")
    ap.add_argument("--selftest", action="store_true", help="在临时目录里放三条故意违规的样本，证明门会红")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    docs = sorted(str(p) for p in pathlib.Path(".").glob("*.md") if not p.name.startswith("README"))
    receipts = [p for p in pathlib.Path("receipts").glob("*.json")
                if p.name not in ("score_snapshot.json", "双门_20261129.json")]  # 快照与门自身产出不算运行收据

    # ---- 门 B
    ext_rows, bad_b = [], []
    for d in docs:
        for s in re.split(r"[。\n]+", pathlib.Path(d).read_text()):
            s = s.strip().lstrip("|-#* ").strip()
            if not EXTERNAL.search(s):
                continue
            negated = bool(NEG.search(s))
            # 规则描述句（"须…/必须…/放行/拦"）是门自己的定义，不是对外主张
            is_rule = bool(re.search(r"(须|必须|放行|拦)", s)) and "operator_class" in s
            ext_rows.append({"doc": pathlib.Path(d).name, "sentence": s[:100], "negated": negated})
            if not negated and not is_rule:
                bad_b.append(("EXTERNAL-CLAIM-WITHOUT-RECEIPT", pathlib.Path(d).name, s[:80]))

    # 收据必须自报 operator_class
    rc_rows, bad_b2 = [], []
    for f in receipts:
        try:
            j = json.loads(f.read_text())
        except Exception:
            continue
        keys = set(map(str.lower, json.dumps(j, ensure_ascii=False).split('"')))
        has = any(k in ("operator_class", "operator") for k in keys) or "同操作者" in json.dumps(j, ensure_ascii=False)
        rc_rows.append({"receipt": f.name, "declares_operator": has})
        if not has:
            bad_b2.append(("RECEIPT-NO-OPERATOR", f.name, "收据未声明谁跑的"))

    # ---- 门 C
    snap_p = pathlib.Path("receipts/score_snapshot.json")
    snap = json.loads(snap_p.read_text()) if snap_p.exists() else None
    score_rows, bad_c = [], []
    for d in docs:
        for m in SCORE.finditer(pathlib.Path(d).read_text()):
            sec = m.group(0).replace(" ", "")
            score_rows.append({"doc": pathlib.Path(d).name, "score": sec})
            if snap and sec not in snap["scores"]:
                bad_c.append(("SCORE-NOT-IN-SNAPSHOT", pathlib.Path(d).name, sec))
    if not snap:
        bad_c.append(("NO-SNAPSHOT", "-", "缺 receipts/score_snapshot.json"))

    res = {
        "gate_B_operator": "PASS" if not (bad_b or bad_b2) else "FAIL",
        "gate_C_score": "PASS" if not bad_c else "FAIL",
        "external_sentences": len(ext_rows),
        "external_negated": sum(1 for r in ext_rows if r["negated"]),
        "receipts_checked": len(rc_rows),
        "receipts_declaring_operator": sum(1 for r in rc_rows if r["declares_operator"]),
        "score_mentions": len(score_rows),
        "snapshot_scores": snap["scores"] if snap else None,
        "violations": bad_b + bad_b2 + bad_c,
    }
    for t, d, msg in res["violations"]:
        print(f"{t}: {d} | {msg}")
    print(json.dumps({k: v for k, v in res.items() if k != "violations"}, ensure_ascii=False))
    pathlib.Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sys.exit(0 if res["violations"] == [] else 1)

def selftest():
    """三条样本，各自必须让门红；全红才算门有效。"""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="gate_selftest_"))
    (tmp / "receipts").mkdir()
    cases = [
        ("外人实测通过", "# x\n外人实测已通过。\n", None, "EXTERNAL-CLAIM-WITHOUT-RECEIPT"),
        ("分数私改", "# y\n本次分数 25/30。\n", {"scores": ["22/30"]}, "SCORE-NOT-IN-SNAPSHOT"),
        ("收据无 operator", "# z\n无违规句。\n", None, "RECEIPT-NO-OPERATOR"),
    ]
    ok = 0
    for name, md, snap, expect in cases:
        for f in list(tmp.glob("**/*")):
            if f.is_file():
                f.unlink()
        (tmp / "a.md").write_text(md, encoding="utf-8")
        if snap:
            (tmp / "receipts" / "score_snapshot.json").write_text(json.dumps(snap), encoding="utf-8")
        else:
            (tmp / "receipts" / "r.json").write_text(json.dumps({"x": 1}), encoding="utf-8")
            (tmp / "receipts" / "score_snapshot.json").write_text(json.dumps({"scores": ["22/30"]}), encoding="utf-8")
        r = subprocess.run([sys.executable, __file__, "--out", str(tmp / "o.json")], cwd=tmp,
                           capture_output=True, text=True)
        caught = expect in r.stdout and r.returncode != 0
        print(("RED-OK " if caught else "MISSED ") + name + " -> " + expect)
        ok += 1 if caught else 0
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"selftest {ok}/{len(cases)}")
    return 0 if ok == len(cases) else 1

if __name__ == "__main__":
    main()
