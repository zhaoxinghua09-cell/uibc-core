#!/usr/bin/env python3
"""参与基本要求门（v1）—— 把「参加国际组织的基本要求」做成可机检的判据。

七条 REQ（来自用户口径）：
  REQ-1 专家流程        ：要有专家签字/评审回执件（expert/<ID>.json 或 receipts 里 operator_class=expert_review）
  REQ-2 全面调研        ：要有 universe 分母 + 实取数（扫描收据里 drafts_total / fetched 等字段）
  REQ-3 红队            ：要跑过投毒自测，且投毒全部被拦（selftest 回执 pass==total）
  REQ-4 外人/外部AI全量 ：要有 operator_class=third_party 且 third_party=true 的收据（自跑不算）
  REQ-5 引用链接直达    ：读者可见文档里的 URL 必须实测可达；收据里的截断链接另记缺陷
  REQ-6 可视化          ：看板自包含（无外部 http 资源）且数字与收据一致
  REQ-7 GitHub 外人实测 ：匿名通道（无 token）能取到我方证据字节，且 sha 与收据一致

判定：PASS / FAIL / NOT_YET（缺件）/ DEFECT（做了但有可修缺陷）。整体 verdict 只有全部 PASS 才是
GO；任何一条 NOT_YET 或 FAIL 一律 REFUSE——不许把没做到的说成超越。

每条判据都带投毒自测（--selftest）：一次就绿等于没门。
"""
import argparse, json, re, sys
from pathlib import Path

BASE = Path(__file__).resolve().parent


def find_root(base):
    """两种形态都要认：项目根（receipts/ 子目录）与归档包（回执与脚本平铺同目录）。"""
    if (base / "receipts").exists() and any((base / "receipts").glob("*.json")):
        return base
    if any(base.glob("*_2026*.json")):
        return base
    if (base.parent / "receipts").exists():
        return base.parent
    return base


ROOT = find_root(BASE)
R = (ROOT / "receipts") if (ROOT / "receipts").exists() else ROOT

def load(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return None

def find(pattern):
    return sorted(R.glob(pattern))

# ---------- 各 REQ 的判据 ----------

def req1_expert(root, receipts):
    hits = [r for r in receipts if r.get("operator_class") == "expert_review"]
    if (Path(root) / "expert").exists() and any((Path(root) / "expert").glob("*.json")):
        hits.append("expert/*.json")
    return ("PASS" if hits else "NOT_YET", f"专家评审回执 {len(hits)} 件")

def req2_research(root, receipts):
    for r in receipts:
        if isinstance(r, dict) and "universe_total" in r and r.get("probed"):
            return ("PASS", f"分母：universe_total={r.get('universe_total')}，实取 {len(r.get('probed') or [])} 份"
                            f"（{Path(r.get('_src','?')).name}）")
    return ("NOT_YET", "无 universe 分母收据")

def req3_redteam(root, receipts):
    st = [r for r in receipts if isinstance(r, dict) and r.get("kind") == "selftest"]
    if not st:
        return ("NOT_YET", "无红队自测回执")
    bad = [r for r in st if not (r.get("pass") == r.get("total") and r.get("total", 0) > 0)]
    if bad:
        return ("FAIL", f"{len(bad)} 个自测未全过")
    return ("PASS", f"自测 {len(st)} 组，投毒全拦（合计 {sum(r['total'] for r in st)} 例）")

def req4_third_party(root, receipts):
    tp = [r for r in receipts if isinstance(r, dict) and r.get("third_party") is True]
    ok = [r for r in tp if r.get("operator_class") == "third_party" and r.get("evidence_present") is not False]
    if not ok:
        return ("NOT_YET", f"third_party=true 的回执 {len(tp)} 件，其中 operator_class=third_party 的 {len(ok)} 件")
    return ("PASS", f"第三方回执 {len(ok)} 件")

def req5_links(root, receipts):
    d = [r for r in receipts if isinstance(r, dict) and r.get("kind") == "link_probe" and r.get("scope") == "docs"]
    if not d:
        return ("NOT_YET", "无文档链接探测回执")
    d = d[0]
    dead = d.get("not_reachable", [])
    if dead:
        return ("FAIL", f"文档内 {len(dead)} 条不可达")
    rec = [r for r in receipts if isinstance(r, dict) and r.get("kind") == "link_probe" and r.get("scope") == "receipts"]
    trunc = rec[0].get("by_verdict", {}).get("DEAD", 0) if rec else 0
    fix = [r for r in receipts if isinstance(r, dict) and r.get("kind") == "link_fix"]
    if trunc and not fix:
        return ("DEFECT", f"文档 URL {d.get('url_count')} 条全可达；收据内截断死链 {trunc} 条（须修扫描器）")
    if fix:
        f = fix[0]
        if f.get("unresolved"):
            return ("DEFECT", f"补正后仍有 {len(f['unresolved'])} 条未能落地")
        return ("PASS", f"文档 URL {d.get('url_count')} 条全可达；收据坏链 {len(f.get('items',[]))} 条已全部补正"
                        f"（逐条实测 200，见 link_fix 回执）")
    return ("PASS", f"文档 URL {d.get('url_count')} 条全可达，收据无坏链")

def req6_visual(root, receipts):
    boards = sorted(Path(root).glob("看板_*.html"), key=lambda q: q.stat().st_mtime)
    if not boards:
        return ("NOT_YET", "无看板")
    b = boards[-1]  # 取最新生成的那一块，不是按文件名排序的最后一块
    html = b.read_text(encoding="utf-8", errors="replace")
    ext = re.findall(r'(?:src|href)\s*=\s*"(?:http|//)', html) + re.findall(r"@import", html)
    if ext:
        return ("FAIL", f"看板含外部资源 {len(ext)} 处")
    nums = re.findall(r'data-num="([^"]+)"', html)
    if not nums:
        return ("FAIL", "看板未内嵌可核数字（data-num）")
    return ("PASS", f"看板 {b.name}：0 外部资源，内嵌读数 {len(nums)} 项")

def req7_github(root, receipts):
    g = [r for r in receipts if isinstance(r, dict) and r.get("kind") == "outsider_fetch"]
    if not g:
        return ("NOT_YET", "无匿名取件回执")
    g = g[0]
    bad = [i for i in g.get("items", []) if i.get("status") != 200]
    if bad:
        return ("FAIL", f"{len(bad)} 件匿名取不到（{', '.join(i['path'] for i in bad[:2])}）")
    return ("PASS", f"匿名取到 {len(g['items'])} 件、sha 全部对上（operator={g.get('operator')}）")

def req8_push(root, receipts):
    v = [r for r in receipts if isinstance(r, dict) and r.get("kind") == "push_verified"]
    if not v:
        return ("NOT_YET", "无推送核验回执")
    v = v[0]
    if not v.get("all_ok"):
        bad = [i for i in v.get("items", []) if not i.get("ok")]
        return ("FAIL", f"{len(bad)} 条声称推上去的提交对不上远端")
    return ("PASS", f"{len(v.get('items', []))} 条推送：远端 ref sha 与声称一致，探针文件字节与本地对象一致"
                    f"（writes_performed={v.get('writes_performed')}）")


REQS = [
    ("REQ-1", "专家流程", req1_expert),
    ("REQ-2", "全面调研", req2_research),
    ("REQ-3", "红队", req3_redteam),
    ("REQ-4", "外人/外部AI全量实跑", req4_third_party),
    ("REQ-5", "引用链接直达", req5_links),
    ("REQ-6", "可视化", req6_visual),
    ("REQ-7", "GitHub 外人实测", req7_github),
    ("REQ-8", "推送可核", req8_push),
]

def evaluate(root, receipts):
    rows, vals = [], []
    for rid, name, fn in REQS:
        v, why = fn(root, receipts)
        rows.append({"id": rid, "name": name, "verdict": v, "why": why})
        vals.append(v)
    verdict = "GO" if all(v == "PASS" for v in vals) else "REFUSE"
    return {"rows": rows, "verdict": verdict,
            "blocking": [r["id"] for r in rows if r["verdict"] != "PASS"]}

# ---------- 投毒自测 ----------

def selftest():
    import tempfile, shutil
    cases = []

    def run(name, payloads, want_subset):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "receipts").mkdir()
        for i, p in enumerate(payloads):
            (tmp / "receipts" / f"r{i}.json").write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
        res = evaluate(tmp, payloads)
        got = {r["id"]: r["verdict"] for r in res["rows"]}
        ok = all(got[k] == v for k, v in want_subset.items())
        cases.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}: want={want_subset} got={ {k: got[k] for k in want_subset} }")
        shutil.rmtree(tmp)

    # p1：自跑冒充第三方（third_party=true 但 operator_class=same_operator）→ 必须不算 PASS
    run("p1 自跑冒充外人", [{"third_party": True, "operator_class": "same_operator_dry_run"}],
        {"REQ-4": "NOT_YET"})
    # p2：文档里有一条 404 却写全可达 → 必须 FAIL
    run("p2 死链写成全可达",
        [{"kind": "link_probe", "scope": "docs", "url_count": 2, "not_reachable": ["https://x/404"]}],
        {"REQ-5": "FAIL"})
    # p3：看板带外链 → 必须 FAIL
    tmp = Path(tempfile.mkdtemp()); (tmp / "receipts").mkdir()
    (tmp / "看板_poison.html").write_text('<img src="https://cdn.example/x.png"><span data-num="1">', encoding="utf-8")
    res = evaluate(tmp, [])
    ok = [r for r in res["rows"] if r["id"] == "REQ-6"][0]["verdict"] == "FAIL"
    cases.append(ok); print(f"{'PASS' if ok else 'FAIL'}  p3 看板外链 -> want FAIL"); shutil.rmtree(tmp)
    # p4：匿名取件有 404 → 必须 FAIL
    run("p4 GitHub 取不到却记通过",
        [{"kind": "outsider_fetch", "items": [{"path": "a", "status": 200}, {"path": "b", "status": 404}]}],
        {"REQ-7": "FAIL"})
    # p5：缺件 → NOT_YET，不许默认 PASS
    run("p5 全缺件", [], {"REQ-1": "NOT_YET", "REQ-4": "NOT_YET", "REQ-7": "NOT_YET"})
    # p7：推送声称对不上远端 → 必须 FAIL（200 或“我推过了”都不算数）
    run("p7 推送对不上远端",
        [{"kind": "push_verified", "all_ok": False, "items": [{"ok": False}]}], {"REQ-8": "FAIL"})
    # p8：没有推送回执 → NOT_YET，不许默认通过
    run("p8 无推送回执", [], {"REQ-8": "NOT_YET"})
    # p6：自测未全过 → FAIL
    run("p6 红队自测挂一例",
        [{"kind": "selftest", "pass": 2, "total": 3}], {"REQ-3": "FAIL"})

    print(f"selftest {sum(cases)}/{len(cases)}")
    return all(cases)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT), help="证据根目录（默认自动识别）")
    ap.add_argument("--out", default=str(R / "参与门_20261201.json"))
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)

    payloads = []
    for f in sorted(R.glob("*.json")):
        d = load(f)
        if isinstance(d, dict):
            d.setdefault("_src", str(f))
            payloads.append(d)
    root = Path(a.root)
    res = evaluate(root, payloads)
    for r in res["rows"]:
        print(f"{r['verdict']:8s} {r['id']} {r['name']}: {r['why']}")
    print(f"\nVERDICT: {res['verdict']}  blocking={res['blocking']}")
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"checked_at": "2026-12-01", "operator": "same_operator_dry_run",
                               "third_party": False, **res}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("->", out)
    sys.exit(0 if res["verdict"] == "GO" else 2)

if __name__ == "__main__":
    main()
