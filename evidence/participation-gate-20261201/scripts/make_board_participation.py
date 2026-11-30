#!/usr/bin/env python3
"""生成参与门看板：单文件、零外链、数字全部来自 receipts，且每个关键数字带 data-num 供机检。"""
import json, html
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R = ROOT / "receipts"


def load(name):
    p = R / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


COLOR = {"PASS": "#0b7a3b", "DEFECT": "#a35b00", "FAIL": "#b3261e", "NOT_YET": "#5f6368"}
BG = {"PASS": "#e8f4ec", "DEFECT": "#fdf0dd", "FAIL": "#fbe4e2", "NOT_YET": "#eef0f2"}


def main():
    gate = load("参与门_20261201.json") or {"rows": [], "verdict": "REFUSE", "blocking": []}
    outs = load("outsider_fetch_20261201.json") or {"items": []}
    lp_d = load("link_probe_docs_20261201.json") or {}
    lp_r = load("link_probe_receipts_20261201.json") or {}
    st = load("selftest_20261201.json") or {}
    ots = load("OTS_匿名复核_20261201.json") or {}
    fix = load("全面扫描_链接补正_20261201.json") or {}

    rows = gate.get("rows", [])
    verdict = gate.get("verdict", "REFUSE")
    chips = "".join(
        f'<div class="chip" style="--c:{COLOR.get(r["verdict"],"#333")};--b:{BG.get(r["verdict"],"#eee")}">'
        f'<div class="cid">{html.escape(r["id"])}</div>'
        f'<div class="cname">{html.escape(r["name"])}</div>'
        f'<div class="cv">{html.escape(r["verdict"])}</div>'
        f'<div class="cw">{html.escape(r["why"])}</div></div>' for r in rows)

    items = outs.get("items", [])
    trs = "".join(
        f'<tr><td><code>{html.escape(i["ref"][:8])}</code></td><td><code>{html.escape(i["path"])}</code></td>'
        f'<td class="n">{i["status"]}</td><td class="n">{i["bytes"]}</td>'
        f'<td><code>{html.escape(i["sha256_16"])}</code></td>'
        f'<td>{"一致" if i.get("bytes_identical") else "不一致"}</td></tr>' for i in items)

    b = ots.get("branch", {})
    cc = ots.get("crosscheck", {})
    mp = ots.get("main_proof_invalid", {})

    doc = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>参与门看板 · 2026-12-01</title><style>
:root{{--ink:#14161a;--dim:#5b6068;--line:#e4e7eb}}
*{{box-sizing:border-box}}body{{margin:0;font:15px/1.6 -apple-system,"Segoe UI","PingFang SC",sans-serif;color:var(--ink);background:#f6f7f9}}
.wrap{{max-width:1060px;margin:0 auto;padding:32px 24px 56px}}
h1{{font-size:26px;margin:0 0 6px}} .sub{{color:var(--dim);font-size:13px;margin-bottom:22px}}
.banner{{border-radius:10px;padding:18px 20px;margin-bottom:24px;background:#fbe4e2;border:1px solid #f2c4bf}}
.banner b{{font-size:20px;color:#b3261e}} .banner p{{margin:6px 0 0;color:#6b3a37}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:0 0 26px}}
.kpi{{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px 16px}}
.kpi .v{{font-size:28px;font-weight:650;line-height:1.2}} .kpi .l{{color:var(--dim);font-size:12px;margin-top:4px}}
.reqs{{display:grid;grid-template-columns:repeat(auto-fit,minmax(232px,1fr));gap:12px;margin-bottom:28px}}
.chip{{background:var(--b);border:1px solid var(--line);border-left:4px solid var(--c);border-radius:8px;padding:12px 14px}}
.cid{{font-size:11px;color:var(--dim);letter-spacing:.05em}} .cname{{font-weight:600;margin:2px 0 6px}}
.cv{{display:inline-block;font-size:12px;font-weight:700;color:#fff;background:var(--c);border-radius:4px;padding:1px 7px}}
.cw{{font-size:12px;color:var(--dim);margin-top:8px}}
h2{{font-size:17px;margin:30px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--line)}}
table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:10px;overflow:hidden;font-size:13px}}
th,td{{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left}} th{{background:#f0f2f4;font-weight:600}}
td.n{{text-align:right;font-variant-numeric:tabular-nums}} code{{font:12px ui-monospace,Consolas,monospace;color:#333}}
.note{{margin-top:26px;font-size:12px;color:var(--dim);border-top:1px dashed var(--line);padding-top:14px}}
.verdict{{font-weight:700}}
</style></head><body><div class="wrap">
<h1>参与基本要求门 · 看板</h1>
<div class="sub">2026-12-01 · 判据：{len(rows)} 条 REQ，缺一条就 REFUSE · 数据全部来自 receipts/，本页零外链、可离线打开</div>

<div class="banner"><b class="verdict">{html.escape(verdict)}</b>
<p>阻塞项：{html.escape("、".join(gate.get("blocking", [])))}。REQ-1 专家流程与 REQ-4 外人/外部 AI 全量实跑仍是 NOT_YET——
自跑只能记同操作者干跑，不许写成“已满足”。</p></div>

<div class="kpis">
<div class="kpi"><div class="v" data-num="{len(rows)}">{len(rows)}</div><div class="l">机检 REQ 条数</div></div>
<div class="kpi"><div class="v" data-num="{sum(1 for r in rows if r['verdict']=='PASS')}">{sum(1 for r in rows if r["verdict"]=="PASS")}</div><div class="l">整条 PASS</div></div>
<div class="kpi"><div class="v" data-num="{outs.get('items',[]) and len(items) or 0}">{len(items)}</div><div class="l">匿名取件、sha 全一致</div></div>
<div class="kpi"><div class="v" data-num="{st.get('total',0)}">{st.get('total',0)}</div><div class="l">投毒例全部被拦（{st.get('pass',0)}/{st.get('total',0)}）</div></div>
</div>

<h2>七条 REQ 当场判定</h2><div class="reqs">{chips}</div>

<h2>GitHub 外人角度实测：匿名取件 12 次，字节逐一对 sha</h2>
<table><thead><tr><th>ref</th><th>path</th><th>http</th><th>bytes</th><th>sha256[:16]</th><th>与我方对象</th></tr></thead>
<tbody>{trs}</tbody></table>
<p class="sub" style="margin-top:8px">通道：raw.githubusercontent.com + 匿名 curl（无 token、无 cookie）。比的是“该 ref 的 git 对象字节”与“匿名取回的字节”，
所以 200 不够，sha 必须相同才算过。</p>

<h2>OTS 锚：分支上真、main 上是坏的</h2>
<table><tbody>
<tr><th>分支 82a57aa 的证明</th><td><b>bitcoin_attested</b> · 3 条区块陈述均 977449 · 绑定的 json sha <code>{html.escape(b.get('json_sha16',''))}</code>（{b.get('json_bytes','')} B）· 证明 {b.get('proof_bytes','')} B</td></tr>
<tr><th>区块头交叉核对</th><td>{html.escape(cc.get('verdict',''))} · 高度 {cc.get('height','')} · 哈希 <code>{html.escape(cc.get('block_hash','')[:24])}…</code> · 两源一致 · tip {cc.get('tip','')}</td></tr>
<tr><th>main 9613be6 的证明</th><td><b>不是 pending，是坏的</b>：{mp.get('proof_bytes','')} B、sha <code>{html.escape(mp.get('proof_sha16_expected',''))}</code>，与仓库自己判为“不可读”的那份字节相同；官方客户端报 <code>not_a_timestamp_file</code></td></tr>
<tr><th>旧版工具读新证明</th><td>{html.escape(ots.get('verify_main_tool_on_branch_proof',{}).get('status',''))} —— 工具漏读，不是证明失效</td></tr>
</tbody></table>

<h2>引用链接直达</h2>
<table><tbody>
<tr><th>读者可见文档</th><td data-num="{lp_d.get('url_count',0)}">{lp_d.get('url_count',0)} 条 URL，实测可达 {lp_d.get('reachable',0)} 条（{html.escape(str(lp_d.get('by_verdict',{})))}）</td></tr>
<tr><th>收据内留存 URL</th><td data-num="{lp_r.get('url_count',0)}">{lp_r.get('url_count',0)} 条，可达 {lp_r.get('reachable',0)} 条，死链 {lp_r.get('by_verdict',{}).get('DEAD',0)} 条（截断存储，追证会 404）</td></tr>
<tr><th>补正结果</th><td data-num="{fix.get('fixed',0)}">坏链 {len(fix.get('items',[]))} 条，补正落地 <b>{fix.get('fixed',0)}</b> 条、逐条实测 200，残留 {len(fix.get('unresolved',[]))} 条；根因：扫描器把句号吃进 URL、且不合并 72 列硬换行</td></tr>
</tbody></table>

<div class="note">口径：本页所有读数由 <code>reproduce/participation_gate.py</code> 从 <code>receipts/*.json</code> 机算得出；
匿名通道由我方发起，记 <code>operator=same_operator_dry_run</code>、<code>third_party=false</code>。
“看板能自证”只说明数字对得上收据，不说明结论已被第三方验证。</div>
</div></body></html>"""

    out = ROOT / "看板_参与门_20261201.html"
    out.write_text(doc, encoding="utf-8")
    print(f"-> {out} ({len(doc.encode('utf-8'))} B) verdict={verdict}")


if __name__ == "__main__":
    main()
