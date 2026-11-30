#!/usr/bin/env python3
"""推送可核 —— 凡说“推上去了”，就用匿名通道把远端 ref 与本地提交对一遍。

判据只有两条，都不需要凭据（公开仓读免费）：
  1. `git ls-remote <url> <ref>` 拿到的 sha，必须等于我们声称推上去的那个提交；
  2. 该提交上的某个文件，要能从 raw.githubusercontent.com 匿名取回，且与本地该提交的对象字节一致。

只核对“已经发生过的推送”，不产生任何写入。写不进去的时候（缺凭据），这个脚本照旧能跑，
正好用来区分“没推”和“推了但没人能看见”。

用法：
  python3 reproduce/verify_pushed.py --claims receipts/push_claims_20261201.json \
      --out receipts/push_verified_20261201.json
"""
import argparse, json, hashlib, subprocess, sys
from pathlib import Path

UA = "Mozilla/5.0 Chrome/120"


def ls_remote(url, ref, timeout=60):
    r = subprocess.run(["git", "ls-remote", url, ref], capture_output=True, text=True, timeout=timeout)
    for line in (r.stdout or "").splitlines():
        sha, name = line.split("\t")
        if name.strip() == ref.strip():
            return sha.strip()
    return None


def raw_bytes(url, timeout=40):
    r = subprocess.run(["curl", "-sS", "-L", "--max-time", str(timeout), "-A", UA, "-o", "-",
                        "-w", "\n%{http_code}", url], capture_output=True, timeout=timeout + 15)
    body, _, tail = r.stdout.rpartition(b"\n")
    code = int(tail.decode().strip()) if tail.strip().isdigit() else 0
    return code, body


def local_blob(repo, sha, path):
    r = subprocess.run(["git", "-C", repo, "cat-file", "blob", f"{sha}:{path}"], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--claims", default="receipts/push_claims_20261201.json")
    ap.add_argument("--out", default="receipts/push_verified_20261201.json")
    a = ap.parse_args()

    claims = json.loads(Path(a.claims).read_text(encoding="utf-8"))["claims"]
    items, bad = [], 0
    for c in claims:
        remote_sha = ls_remote(c["repo_url"], c["ref"])
        ref_ok = bool(remote_sha) and remote_sha.startswith(c["sha"])
        blob_ok, code, bsha = None, 0, None
        if c.get("probe_path"):
            code, body = raw_bytes(f"https://raw.githubusercontent.com/{c['repo']}/{remote_sha}/{c['probe_path']}")
            local = local_blob(c["repo_path"], remote_sha, c["probe_path"]) if remote_sha and Path(c["repo_path"]).exists() else None
            bsha = hashlib.sha256(body).hexdigest()[:16] if body else None
            lsha = hashlib.sha256(local).hexdigest()[:16] if local else None
            blob_ok = (code == 200 and bsha == lsha)
        ok = ref_ok and (blob_ok is not False)
        bad += 0 if ok else 1
        items.append({"repo": c["repo"], "ref": c["ref"], "claimed_sha": c["sha"][:12],
                      "remote_sha": (remote_sha or "")[:12], "ref_matches": ref_ok,
                      "probe_path": c.get("probe_path"), "probe_http": code,
                      "probe_sha16": bsha, "blob_identical": blob_ok, "ok": ok})
        print(f"{'OK  ' if ok else 'FAIL'} {c['repo']:28s} {c['ref']:34s} claimed={c['sha'][:8]} remote={(remote_sha or 'MISSING')[:8]}")

    payload = {"kind": "push_verified", "checked_at": "2026-12-01",
               "method": "git ls-remote（匿名读）+ raw 取该提交上的文件并与本地对象比 sha",
               "items": items, "all_ok": bad == 0,
               "writes_performed": 0,
               "operator": "same_operator_dry_run", "third_party": False,
               "note": "只核对已发生的推送；本轮没有任何写入。"}
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nall_ok={bad == 0} -> {out}")
    sys.exit(0 if bad == 0 else 2)


if __name__ == "__main__":
    main()
