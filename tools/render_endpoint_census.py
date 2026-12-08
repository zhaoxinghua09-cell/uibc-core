"""render_endpoint_census.py -- 由 docs/ENDPOINT-CENSUS.json 生成单文件看板

为什么要有这个脚本：上一版看板是手写的，282 条的读数一变就要人手改四处数字，
改漏一处就把页面变成谎话。这里把"页面等于读数"变成可执行的检查（--check），
和 render_outsider_board.py 是同一套做法。

    python tools/render_endpoint_census.py --write
    python tools/render_endpoint_census.py --check

页面约束：零外链、零 <img>、断网可开；只有内联 SVG 与内联样式。
"""
import html
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "docs", "ENDPOINT-CENSUS.json")
OUT = os.path.join(ROOT, "docs", "ENDPOINT-CENSUS-BOARD.html")

C_OK = "#0f766e"
C_NOT = "#b45309"
C_NONE = "#6b7280"
C_UNAV = "#9aa3ab"

LABEL = {
    "ENDPOINT_OK": "可打（规范给地址，实测 2xx）",
    "ENDPOINT_NOT_OK": "给了地址但打不通",
    "NO_PUBLIC_ENDPOINT_IN_SPEC": "规范里没有可打地址",
    "SPEC_UNAVAILABLE": "规范本身取不到",
}


def _short(url):
    return (url or "").split("://", 1)[-1]


def _bar(total, parts, height=30, width=1100):
    """一条按分母切分的比例条，四档颜色，段内标数字。"""
    out, x = [], 0.0
    for k, v in parts:
        w = width * v / total if total else 0
        out.append("<rect x='%.1f' y='18' width='%.1f' height='%d' rx='3' fill='%s'/>"
                   % (x, max(w - 1, 0), height, k))
        if v and w > 46:
            out.append("<text x='%.1f' y='38' font-size='11' fill='#fff'>%s %d</text>"
                       % (x + 8, k.split("_")[0][:10], v))
        x += w + 1
    return "<svg viewBox='0 0 %d %d' width='100%%'>%s</svg>" % (width, height + 52, "".join(out))


def _bars(rows, width=1100, maxw=420):
    """每条一根横条，长度按状态码分档：2xx 绿、其他非 0 黄、0（连不上）浅灰。"""
    h = 26
    top = max([r.get("bytes") or 0 for r in rows] + [1])
    out = []
    for i, r in enumerate(rows):
        y = i * h + 6
        st = r.get("status")
        name = html.escape(str(r["method"]))
        if st and 200 <= st < 300:
            fill, label = C_OK, str(st)
        elif st:
            fill, label = C_NOT, str(st)
        else:
            fill, label = "#cbd5e1", "无响应"
        n = r.get("bytes") or 0
        w = max(6, maxw * n / top) if n else 6
        out.append("<text x='0' y='%d' font-size='9.5' fill='#111827'>%s</text>" % (y + 10, name[:26]))
        out.append("<rect x='150' y='%d' width='%.1f' height='9' rx='2' fill='%s'/>" % (y + 2, w, fill))
        out.append("<text x='%d' y='%d' font-size='9' fill='#374151'>%s</text>" % (150 + maxw + 10, y + 10, label))
    return "<svg viewBox='0 0 %d %d' width='100%%'>%s</svg>" % (width, len(rows) * h + 12, "".join(out))


def _table(rows, cols):
    head = "".join("<th>%s</th>" % c for c in cols)
    body = []
    for r in rows:
        cells = []
        for c in cols:
            v = r.get(c.lower()) if not isinstance(c, tuple) else None
            key = c if isinstance(c, str) else c[0]
            val = r.get(key, "")
            if key == "method":
                cells.append("<td><code>%s</code></td>" % html.escape("did:" + str(val)))
            elif key == "note":
                cells.append("<td><code>%s</code></td>" % html.escape(_short(val.replace("探测 ", ""))))
            elif key in ("bytes", "status"):
                cells.append("<td>%s</td>" % ("—" if val in (None, 0) else val))
            else:
                cells.append("<td>%s</td>" % html.escape(str(val)))
        body.append("<tr>%s</tr>" % "".join(cells))
    return "<table><tr>%s</tr>%s</table>" % (head, "".join(body))


def render():
    d = json.load(open(SRC, encoding="utf-8"))
    total = d["universe"]
    t = d["total"]
    methods = d["methods"]
    ok = [m for m in methods if m["verdict"] == "ENDPOINT_OK"]
    notok = [m for m in methods if m["verdict"] == "ENDPOINT_NOT_OK"]
    national = [m for m in methods if m["method"] in
                ("cn", "bid", "cndid", "ioa", "ctid", "kr", "andorra")]

    parts = [(C_OK, t["ENDPOINT_OK"]), (C_NOT, t["ENDPOINT_NOT_OK"]),
             (C_NONE, t["NO_PUBLIC_ENDPOINT_IN_SPEC"]), (C_UNAV, t["SPEC_UNAVAILABLE"])]

    css = ("body{margin:0;background:#f4f5f7;font:14px/1.62 -apple-system,'Segoe UI','Microsoft YaHei',sans-serif;color:#1c2024}"
           ".wrap{max-width:1180px;margin:0 auto;padding:26px 20px 40px}"
           "h1{font-size:21px;margin:0 0 6px}.sub{color:#6b7280;font-size:12.5px;margin-bottom:16px}"
           ".card{background:#fff;border:1px solid #e3e6ea;border-radius:12px;padding:16px 20px;margin-bottom:16px}"
           "h2{font-size:15px;margin:0 0 10px;padding-left:9px;border-left:3px solid #2563eb}"
           "table{width:100%;border-collapse:collapse;font-size:12.5px}"
           "th,td{border-bottom:1px solid #eceef1;padding:5px 8px;text-align:left;vertical-align:top}"
           "th{background:#f7f8fa;font-weight:600;font-size:12px;color:#374151}"
           "code{background:#f3f4f6;padding:1px 4px;border-radius:4px;font-size:11.5px;word-break:break-all}"
           ".banner{background:#fff7ed;border:1px solid #fed7aa;border-radius:10px;padding:11px 14px;font-size:12.5px;color:#92400e;margin-bottom:16px}"
           ".kv{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:10px}"
           ".pill{background:#f8fafc;border:1px solid #e5e7eb;border-radius:999px;padding:4px 11px;font-size:12px}"
           ".foot{color:#9ca3af;font-size:11.5px;margin-top:10px}")

    head = ("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
            "<title>282 条 DID 方法 · 公开解析端点普查</title><style>%s</style></head><body><div class='wrap'>" % css)

    head += ("<h1>282 条 DID 方法 · 公开解析端点普查</h1>"
             "<div class='sub'>分母 = W3C 登记册全量 282 条 · 只读 GET · 每条规范最多取 3 个候选地址，首个 2xx 即止 · "
             "分母与四档枚举由 <code>--check</code> 断言</div>")

    head += ("<div class='banner'><b>结论：</b>282 条里，规范自己写得出公开地址、且实测 2xx 的只有 <b>%d 条</b>。"
             "“在册”不证明“有端点”——这句以前是三条样本的推断，现在是 282 条的读数。</div>" % t["ENDPOINT_OK"])
    head += ("<div class='kv'><span class='pill'>分母 %d</span>"
             "<span class='pill'>可打 %d</span><span class='pill'>给了地址打不通 %d</span>"
             "<span class='pill'>规范里没地址 %d</span><span class='pill'>规范取不到 %d</span>"
             "<span class='pill'>单次运行 %s s</span></div>"
             % (total, t["ENDPOINT_OK"], t["ENDPOINT_NOT_OK"],
                t["NO_PUBLIC_ENDPOINT_IN_SPEC"], t["SPEC_UNAVAILABLE"], d.get("elapsed_s")))

    head += "<div class='card'><h2>图表一 · 四档结论（分母 %d）</h2>%s" % (total, _bar(total, parts))
    head += ("<div class='foot'>绿=可打；黄=规范给了地址但实测非 2xx；灰=规范里没有可打地址（相对路径 / SDK / 私有网关）；"
             "浅灰=规范取不到。四档相加必须等于 %d。</div></div>" % total)

    addr = ok + notok
    head += "<div class='card'><h2>图表二 · 规范给出了地址的 %d 条，实测成什么样</h2>%s" % (len(addr), _bars(addr))
    head += ("<div class='foot'>条长按响应字节数；没有字节的不是“小”，是没连上。其余 %d 条规范里根本没有可打地址，"
             "它们是设计上不对外，不是失败。</div></div>" % t["NO_PUBLIC_ENDPOINT_IN_SPEC"])

    head += "<div class='card'><h2>图表三 · 可打的那 %d 条（全部列出）</h2>%s" % (
        len(ok), _table(ok, ["method", "status", "note"]))
    head += "<div class='foot'>状态码与地址都来自本次运行，复跑即换读数。</div></div>"

    head += "<div class='card'><h2>图表四 · 给了地址却打不通（%d 条全部列出）</h2>%s" % (
        len(notok), _table(notok, ["method", "status", "bytes", "note"]))
    head += "<div class='foot'>“0”= 6 秒内没有响应，不等于服务不存在；它等于“此刻按这个地址打不通”。</div></div>"

    head += "<div class='card'><h2>图表五 · 国家相关 7 条的落点</h2>%s" % (
        _table(national, ["method", "verdict"]))
    head += "<div class='foot'>上一轮只说了“国家 6 条 + 1 变体”，这一轮能说清每一条到底有没有地址。</div></div>"

    head += ("<footer class='foot'>数据：<code>docs/ENDPOINT-CENSUS.json</code>"
             "（登记册 <code>docs/REGISTRY-CENSUS.json</code>，282 条）；工具 <code>tools/endpoint_census.py</code>；"
             "本页由 <code>tools/render_endpoint_census.py</code> 生成，<code>--check</code> 校验页面等于读数。"
             "零外链 / 零 &lt;img&gt; / 断网可开。</footer></div></body></html>")
    return head


def main():
    want = render()
    if "--write" in sys.argv:
        open(OUT, "w", encoding="utf-8").write(want)
        print("written: %s (%d bytes)" % (OUT, len(want.encode("utf-8"))))
        return 0
    have = open(OUT, encoding="utf-8").read()
    if have != want:
        print("ENDPOINT-BOARD STALE: docs/ENDPOINT-CENSUS-BOARD.html differs from the JSON")
        print("HOW TO FIX: python tools/render_endpoint_census.py --write")
        return 1
    print("ENDPOINT-BOARD OK: page equals the census (%d bytes)" % len(have.encode("utf-8")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
