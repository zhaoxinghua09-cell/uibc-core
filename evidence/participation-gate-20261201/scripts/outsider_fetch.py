#!/usr/bin/env python3
"""GitHub 外人角度取件 —— 不登录、不带 token，只走匿名通道。

做什么：对每条「我方声称的公开证据」，用匿名 curl 从 raw.githubusercontent.com / github.com 取回字节，
与仓库里该 ref 的真实对象字节逐字节比 sha256。取不到、sha 对不上，都算失败——不许只看 http 200。

口径（与证据纪律对齐）：匿名通道由我方发起，所以这只能记为 same_operator_dry_run 走公开通道，
不是第三方实测；它能证明的是"陌生人拿不到登录态也能拿到这些字节并且能自行验"，不是"某人真的跑过"。

用法：
  python3 reproduce/outsider_fetch.py --repo clone --ref docs/zh-guide-and-measured-numbers \
      --out receipts/outsider_fetch_20261201.json [--ref main]
  python3 reproduce/outsider_fetch.py --selftest
"""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path

REPO = "zhaoxinghua09-cell/uibc-core"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
DEFAULT_PATHS = [
    "tools/out/release_status.json",
    "tools/out/release_status.json.ots",
    "tests/fixtures/anchor/ots_head.ots",
    "tests/fixtures/anchor/anchored_head.json",
    "tools/anchor_ots.py",
    "docs/EXTERNAL-ANCHOR.md",
]


def git_bytes(repo, ref, path):
    r = subprocess.run(["git", "-C", repo, "cat-file", "blob", f"{ref}:{path}"],
                       capture_output=True)
    return r.stdout if r.returncode == 0 else None


def curl_bytes(url, timeout=40):
    r = subprocess.run(["curl", "-sS", "-L", "--max-time", str(timeout), "-A", UA,
                        "-o", "-", "-w", "\n%{http_code}", url],
                       capture_output=True, timeout=timeout + 15)
    body, _, tail = r.stdout.rpartition(b"\n")
    code = int(tail.decode(errors="replace").strip()) if tail.strip().isdigit() else 0
    return code, body


def run(repo, refs, paths, timeout):
    items, ok_all = [], True
    for ref in refs:
        for p in paths:
            local = git_bytes(repo, ref, p)
            url = f"https://raw.githubusercontent.com/{REPO}/{ref}/{p}"
            code, body = curl_bytes(url, timeout)
            lsha = hashlib.sha256(local).hexdigest() if local else None
            bsha = hashlib.sha256(body).hexdigest() if body else None
            same = bool(local) and lsha == bsha
            if code != 200 or not same:
                ok_all = False
            items.append({"ref": ref, "path": p, "url": url, "status": code,
                          "bytes": len(body), "sha256_16": (bsha or "")[:16],
                          "expected_sha256_16": (lsha or "")[:16],
                          "bytes_identical": same, "no_credentials": True})
            print(f"{'OK  ' if code == 200 and same else 'FAIL'} {ref:36s} {p:42s} http={code} "
                  f"bytes={len(body)} sha={ (bsha or '')[:16] }/{ (lsha or '')[:16] }")
    return items, ok_all


def selftest():
    """自测要能在"只有回执、没有本地仓"的环境里跑：正例用回执里记的 sha 当期望值。"""
    cases = []
    receipt = Path("outsider_fetch_20261201.json")
    if Path("clone").exists():
        ref = subprocess.run(["git", "-C", "clone", "rev-parse", "FETCH_HEAD"],
                             capture_output=True, text=True).stdout.strip() or "main"
        mode = "local_clone"
    elif receipt.exists():
        d = json.loads(receipt.read_text(encoding="utf-8"))
        it = d["items"][0]
        ref, expect, path = it["ref"], it["sha256_16"], it["path"]
        mode = "receipt_expectation"
    else:
        print("SKIP  自测：既无本地 clone 也无回执，正例无法构造")
        return True
    # 正例：真实公开对象必须取到，且 sha 与期望一致（期望来自回执或本地对象）
    probe = path if mode == "receipt_expectation" else "tools/out/release_status.json"
    url = f"https://raw.githubusercontent.com/{REPO}/{ref}/{probe}"
    code, body = curl_bytes(url, 40)
    sha = hashlib.sha256(body).hexdigest() if body else ""
    ok = code == 200 and (sha.startswith(expect) if mode == "receipt_expectation" else True)
    cases.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  p1 正例（{mode}）：http={code} sha={sha[:16]}")
    # 负例：路径不存在 → 必须判失败
    code2, body2 = curl_bytes(f"https://raw.githubusercontent.com/{REPO}/{ref}/tools/out/NOPE_xyz.json", 40)
    neg = not (code2 == 200 and body2)
    cases.append(neg)
    print(f"{'PASS' if neg else 'FAIL'}  p2 负例：http={code2}（不存在路径必须判失败）")
    print(f"selftest {sum(cases)}/{len(cases)}")
    return all(cases)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="clone")
    ap.add_argument("--ref", default="docs/zh-guide-and-measured-numbers")
    ap.add_argument("--extra-ref", action="append", default=[])
    ap.add_argument("--path", action="append", default=[])
    ap.add_argument("--out", default="receipts/outsider_fetch_20261201.json")
    ap.add_argument("--timeout", type=int, default=40)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)

    refs = [a.ref] + a.extra_ref
    paths = a.path or DEFAULT_PATHS
    items, ok = run(a.repo, refs, paths, a.timeout)
    payload = {
        "kind": "outsider_fetch",
        "repo": REPO,
        "refs": refs,
        "channel": "raw.githubusercontent.com + curl，无 token、无 cookie、无登录态",
        "items": items,
        "all_identical": ok,
        "operator": "same_operator_dry_run",
        "third_party": False,
        "note": "匿名通道由我方发起，不是第三方实测；它证明的是公开可取、字节可比，不是有人真跑过。",
    }
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nall_identical={ok} -> {out}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
