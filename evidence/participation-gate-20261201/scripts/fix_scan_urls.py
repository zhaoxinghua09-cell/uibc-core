#!/usr/bin/env python3
"""收据链接补正 —— 修掉扫描器写进收据的坏 URL，并把每条的修法留成回执。

坏 URL 两种形态（都在 receipts/全面扫描_20261129.json 的 repo_urls 里）：
  A. 尾部带标点：草稿里 URL 后面紧跟句号，正则把句号吃进 URL。
  B. 被换行截断：草稿按 72 列硬换行，URL 跨行时只匹配到前半截（以 '-' 收尾）。
修法：A 直接剥尾部标点并复测；B 回 IETF archive 重取该份草稿，用修好的抽取器（先合并行内换行、
再剥尾部标点）拿到整条，并实测 200。旧收据不改写，另存补正回执。

用法：
  python3 reproduce/fix_scan_urls.py --receipt receipts/全面扫描_20261129.json \
      --out receipts/全面扫描_链接补正_20261201.json
"""
import argparse, json, re, subprocess
from pathlib import Path

URL_OK = re.compile(r"https?://(?:www\.)?github\.com/[A-Za-z0-9._\-]+/[A-Za-z0-9._\-]+")
UA = "Mozilla/5.0 Chrome/120"


def fetch(url, timeout=40):
    r = subprocess.run(["curl", "-sS", "-L", "--max-time", str(timeout), "-A", UA, "-o", "-", "-w", "\n%{http_code}", url],
                       capture_output=True, timeout=timeout + 15)
    body, _, tail = r.stdout.rpartition(b"\n")
    code = int(tail.decode().strip()) if tail.strip().isdigit() else 0
    return code, body


def extract_fixed(text):
    """合并行内换行后再抽 URL，最后剥掉尾部标点——这就是扫描器该有的行为。"""
    # 草稿按 72 列换行，续行前面还有缩进：既要拼 "x\nx"，也要拼 "x\n   y"
    t = re.sub(r"(?<=[A-Za-z0-9._\-/])\r?\n(?:[ \t]{1,4})?(?=[A-Za-z0-9._\-/])", "", text)
    urls = []
    for m in URL_OK.finditer(t):
        u = m.group(0).rstrip(".,;:_-")
        if u not in urls:
            urls.append(u)
    return urls


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--receipt", default="receipts/全面扫描_20261129.json")
    ap.add_argument("--out", default="receipts/全面扫描_链接补正_20261201.json")
    a = ap.parse_args()

    d = json.loads(Path(a.receipt).read_text(encoding="utf-8"))
    items, unresolved = [], []
    for p in d.get("probed", []):
        for u in p.get("repo_urls", []):
            if URL_OK.fullmatch(u) and not u.endswith((".", "-", "_")):
                continue
            kind = "A_trailing_punct" if not u.endswith(("-", "_")) else "B_truncated"
            fixed, status, how = None, 0, None

            if kind == "A_trailing_punct":
                cand = u.rstrip(".,;:_-")
                status, body = fetch(cand)
                if status == 200:
                    fixed, how = cand, "剥尾部标点后复测 200"
            else:
                draft = f"https://www.ietf.org/archive/id/{p['name']}-{p.get('rev', 0):02d}.txt"
                scode, body = fetch(draft)
                if scode == 200:
                    prefix = u.rsplit("/", 1)[0] + "/"
                    tail = u.rsplit("/", 1)[1]
                    for cand in extract_fixed(body.decode("utf-8", "replace")):
                        if cand.startswith(prefix) and cand.split("/")[-1].startswith(tail.rstrip("-")):
                            c, _ = fetch(cand)
                            if c == 200:
                                fixed, status, how = cand, c, f"回取 {p['name']}-{p.get('rev',0):02d} 正文合并换行后重抽，实测 200"
                                break
            rec = {"draft": p["name"], "rev": p.get("rev"), "bad_url": u, "kind": kind,
                   "fixed_url": fixed, "status": status, "how": how}
            items.append(rec)
            if not fixed:
                unresolved.append(rec)
            print(f"{'OK  ' if fixed else 'FAIL'} {u[:78]:78s} -> {fixed}")

    payload = {"kind": "link_fix", "source_receipt": a.receipt, "checked_at": "2026-12-01",
               "root_cause": "sweep_universe.py 的正则把草稿里 URL 后的句号吃进去，且不合并 72 列硬换行，"
                             "导致跨行 URL 只留半截；修法见 fix_scan_urls.py extract_fixed()",
               "items": items, "fixed": sum(1 for i in items if i["fixed_url"]),
               "unresolved": unresolved,
               "operator": "same_operator_dry_run", "third_party": False}
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nfixed {payload['fixed']}/{len(items)} -> {out}")
    raise SystemExit(0 if not unresolved else 2)


if __name__ == "__main__":
    main()
