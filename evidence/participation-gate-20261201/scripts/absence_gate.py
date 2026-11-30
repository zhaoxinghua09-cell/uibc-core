#!/usr/bin/env python3
"""缺席主张门 v2：位置清单必须能"落地"——文件存在，或检索可复述。

v1 的漏洞：`searched_locations` 是自由文本（"conformance/*/vectors.json 的字段"），
人能读、机不能核，等于还是靠人相信。v2 要求每条位置要么是**磁盘上真实存在的路径**，
要么是**可复述的检索动作**（query + 结果 + 日期），缺一即 FAIL。

位置项两种形态：
  {"kind":"file","ref":"work/repos/pidlisnyi_aps/conformance/regulated-action/v0/vectors.json"}
  {"kind":"query","ref":"GitHub 检索: bounded capability receipts","result":"0 命中","at":"2026-11-29"}
  {"kind":"url","ref":"https://...","at":"2026-11-29"}

判定：absence / retracted 类须 ≥3 项；其中 ≥1 项为 kind=file 且文件真实存在；
kind=query 必须带 result 与 at；kind=url 必须带 at。
"""
import argparse, json, pathlib, re, shutil, subprocess, sys, tempfile

MARK = re.compile(r"(没有|无记录|缺\s|缺失|未发布|0\s*行|尚未|零\s*行|absent)", re.I)

def sentences(text):
    out = []
    for raw in re.split(r"[。\n]+", text):
        s = raw.strip().lstrip("|-#* ").strip()
        if len(s) >= 6 and MARK.search(s):
            out.append(s)
    return out

def check_locations(c):
    probs, nfile = [], 0
    need = 3 if c["type"] in ("absence", "retracted") else 0
    locs = c.get("searched_locations", [])
    for loc in locs:
        if isinstance(loc, str):
            probs.append(f"位置是自由文本、机不能核: {loc[:40]}")
            continue
        k = loc.get("kind")
        if k == "file":
            nfile += 1
            if not pathlib.Path(loc["ref"]).exists():
                probs.append(f"文件不存在: {loc['ref']}")
        elif k == "query":
            if not loc.get("result") or not loc.get("at"):
                probs.append(f"检索缺结果或日期: {str(loc.get('ref'))[:40]}")
        elif k == "url":
            if not loc.get("at"):
                probs.append(f"URL 缺抓取日期: {str(loc.get('ref'))[:40]}")
        else:
            probs.append(f"未知位置类型: {k}")
    if len(locs) < need:
        probs.append(f"位置不足 {need} 处（现有 {len(locs)}）")
    if need and nfile == 0:
        probs.append("没有一处可指认的本地文件（全为检索/URL）")
    return probs

def selftest():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="abs2_"))
    (tmp / "r.json").write_text(json.dumps({"claims": [
        {"id": "X", "type": "absence", "match": ["某家没有"],
         "searched_locations": ["文档文件"]}]}), encoding="utf-8")
    (tmp / "a.md").write_text("# t\n某家没有一致性记录。\n", encoding="utf-8")
    r = subprocess.run([sys.executable, __file__, "--registry", "r.json", "--json", "o.json"],
                       cwd=tmp, capture_output=True, text=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print("RED-OK" if r.returncode != 0 and "自由文本" in r.stdout else "MISSED")
    return 0 if r.returncode != 0 else 1

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default="缺席主张登记.json")
    ap.add_argument("--json", default="receipts/缺席门_20261129.json")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    reg = json.loads(pathlib.Path(a.registry).read_text())
    ids = {c["id"]: c for c in reg["claims"]}
    docs = sorted(str(p) for p in pathlib.Path(".").glob("*.md") if not p.name.startswith("README"))

    rows, bad = [], []
    for c in reg["claims"]:
        for p in check_locations(c):
            bad.append(("LOCATION", c["id"], p))
    for d in docs:
        for s in sentences(pathlib.Path(d).read_text()):
            flat = re.sub(r"[*`_·]", "", s)
            hit = next((c for c in reg["claims"]
                        if all(k.lower() in flat.lower() for k in c["match"])), None)
            if not hit:
                bad.append(("UNREGISTERED", pathlib.Path(d).name, s[:90]))
                rows.append({"doc": pathlib.Path(d).name, "sentence": s[:90], "status": "UNREGISTERED"})
                continue
            if hit["type"] == "narrative" and hit.get("linked_claim") not in ids:
                bad.append(("DANGLING", pathlib.Path(d).name, hit["id"]))
            rows.append({"doc": pathlib.Path(d).name, "sentence": s[:90], "status": "ok", "claim": hit["id"]})

    absence = [c for c in reg["claims"] if c["type"] in ("absence", "retracted")]
    files_ok = sum(1 for c in absence for loc in c["searched_locations"]
                   if isinstance(loc, dict) and loc.get("kind") == "file" and pathlib.Path(loc["ref"]).exists())
    res = {"gate": "PASS" if not bad else "FAIL", "sentences": len(rows),
           "ok": sum(1 for r in rows if r["status"] == "ok"),
           "unregistered": sum(1 for r in rows if r["status"] == "UNREGISTERED"),
           "absence_claims": sum(1 for c in reg["claims"] if c["type"] == "absence"),
           "retracted_claims": sum(1 for c in reg["claims"] if c["type"] == "retracted"),
           "locations_total": sum(len(c["searched_locations"]) for c in absence),
           "locations_file_verified": files_ok,
           "violations": bad, "rows": rows}
    for t, a1, m in bad[:12]:
        print(f"{t}: {a1} | {m}")
    print(json.dumps({k: v for k, v in res.items() if k not in ("violations", "rows")}, ensure_ascii=False))
    pathlib.Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sys.exit(0 if not bad else 1)

if __name__ == "__main__":
    main()
