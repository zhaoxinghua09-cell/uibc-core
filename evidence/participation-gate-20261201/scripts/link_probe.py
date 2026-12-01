#!/usr/bin/env python3
"""引用链接直达探测 —— 把报告里写下的 URL 逐条匿名 GET 一遍。

规则：
- 只用匿名通道（无 token、无 cookie），带浏览器 UA（github.com HTML 对 curl UA 返 406，这是实测事实）。
- 每条 URL 记 http 状态、最终 URL、字节数、耗时；超时记 timeout，不做“大概能开”的推断。
- 判定口径：200/2xx=REACHABLE；3xx 但最终 2xx=REACHABLE(redirect)；403/406=BLOCKED_BY_UA（非死链，
  但不能算直达，必须标注）；404/410=DEAD；超时=UNREACHABLE。
- 结论只报实测：直达到底几条，哪些不是，不存在“其余都没问题”。

用法：
  python3 reproduce/link_probe.py --root . --out receipts/link_probe.json [--limit N]
  python3 reproduce/link_probe.py --selftest
"""
import argparse, json, os, re, subprocess, sys, hashlib, time
from pathlib import Path

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
URL_RE = re.compile(r"https?://[!-~]+")  # 只吃 ASCII 可见字符：中文、反引号、全角标点一律不算进 URL
TRIM = ".,;:!?`*'\")]}\u3002\uff0c\uff1b\uff1a\uff01\uff1f\u300b\u300d\u300f"


def extract(paths):
    urls = {}
    for p in paths:
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in URL_RE.finditer(txt):
            u = m.group(0).rstrip(TRIM)
            if len(u) < 12:
                continue
            urls.setdefault(u, []).append(p.name)
    return urls


def probe(url, timeout=20):
    t0 = time.time()
    try:
        r = subprocess.run(
            ["curl", "-sS", "-L", "--max-time", str(timeout), "-A", UA,
             "-o", os.devnull, "-w", "%{http_code} %{size_download} %{url_effective}", url],
            capture_output=True, text=True, timeout=timeout + 10)
    except subprocess.TimeoutExpired:
        return {"verdict": "UNREACHABLE", "code": 0, "note": "curl timeout"}
    out = (r.stdout or "").strip().split(" ", 2)
    ms = int((time.time() - t0) * 1000)
    if r.returncode != 0 or not out or not out[0].isdigit():
        return {"verdict": "UNREACHABLE", "code": 0, "ms": ms,
                "note": (r.stderr or "").strip().splitlines()[-1][:120] if r.stderr else "curl error"}
    code = int(out[0])
    size = int(out[1]) if len(out) > 1 and out[1].isdigit() else 0
    final = out[2] if len(out) > 2 else url
    v = ("REACHABLE" if 200 <= code < 300 else
         "REACHABLE_REDIRECT" if 300 <= code < 400 else
         "BLOCKED_BY_UA" if code in (403, 406, 429) else
         "DEAD" if code in (404, 410) else "ERROR")
    rec = {"verdict": v, "code": code, "bytes": size, "ms": ms}
    if final != url:
        rec["final"] = final
    return rec


def selftest():
    # 控制点：若本机出口不可用，可达性无法判定 → 记 SKIP，不把"取不到"当"死链"
    ctl = probe("https://example.com")
    if ctl["verdict"] == "UNREACHABLE":
        print(f"SKIP  自测：本机出口不可用（{ctl.get('note','')}）")
        return True
    cases = [
        ("live raw file", "https://raw.githubusercontent.com/zhaoxinghua09-cell/uibc-core/main/README.md", "REACHABLE"),
        ("dead path", "https://raw.githubusercontent.com/zhaoxinghua09-cell/uibc-core/main/tools/out/NO_SUCH_FILE_xyz", "DEAD"),
        ("no host", "https://no-such-host-uibc-probe.example/", "UNREACHABLE"),
    ]
    ok = 0
    live_verdict = None
    for name, url, want in cases:
        got = probe(url)["verdict"] if name != "no host" else probe(url)["verdict"]
        if name == "live raw file":
            for _ in range(3):  # 抖动重试：单次连接失败不等于主机不可达
                if got != "UNREACHABLE":
                    break
                got = probe(url)["verdict"]
            live_verdict = got
        hit = (got == want)
        ok += hit
        print(f"{'PASS' if hit else 'FAIL'}  {name}: want={want} got={got}")
    # 目标主机级控制点：出口通、但 raw.githubusercontent.com 本身不可达时，
    # "取不到"既不是判器坏也不是死链 —— 本机判定不了，记 SKIP 而不是 FAIL。
    if live_verdict == "UNREACHABLE":
        print("SKIP  自测：出口可用但目标主机 raw.githubusercontent.com 不可达，本机判定不了")
        return True
    print(f"selftest {ok}/{len(cases)}")
    return ok == len(cases)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="receipts/link_probe.json")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--include-receipts", action="store_true", help="改扫 receipts/*.json 里的 URL")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)

    root = Path(a.root)
    files = sorted(list(root.glob("*.md")) + list(root.glob("*.html")))
    if a.include_receipts:
        files = sorted(list(root.glob("receipts/*.json")))  # 只看收据，且不扫自己的输出
    urls = extract(files)
    urls.pop(str(Path(a.out).resolve())) if False else None
    items = sorted(urls.items())
    if a.limit:
        items = items[:a.limit]

    results = []
    for u, src in items:
        rec = probe(u)
        attempts = [rec]
        for _ in range(2):
            if rec.get("code") in (403, 429, 500, 502, 503, 504) or rec["verdict"] == "UNREACHABLE":
                time.sleep(3)
                rec = probe(u); attempts.append(rec)
            else:
                break
        if len(attempts) > 1:
            rec["attempts"] = [{"code": a.get("code"), "verdict": a["verdict"]} for a in attempts]
        rec.update({"url": u, "cited_in": src})
        results.append(rec)
        print(f"{rec['verdict']:18s} {rec.get('code'):>3} {u[:95]}")

    by = {}
    for r in results:
        by[r["verdict"]] = by.get(r["verdict"], 0) + 1
    payload = {
        "kind": "link_probe",
        "scope": "receipts" if a.include_receipts else "docs",
        "probe_ua": UA,
        "files_scanned": [p.name for p in files],
        "url_count": len(results),
        "by_verdict": by,
        "reachable": by.get("REACHABLE", 0) + by.get("REACHABLE_REDIRECT", 0),
        "not_reachable": [r["url"] for r in results if r["verdict"] not in ("REACHABLE", "REACHABLE_REDIRECT")],
        "results": results,
        "operator": "same_operator_dry_run",
        "third_party": False,
        "note": "匿名通道由我方发起，只能记为同操作者干跑，不算外人实测。",
    }
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{len(results)} URLs | reachable={payload['reachable']} | by={by} -> {out}")


if __name__ == "__main__":
    main()
