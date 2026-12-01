#!/usr/bin/env python3
"""D11「外人可复跑性」机检 —— 用文件清单量"陌生人能不能在别人机器上跑起来"。

口径（全部只看文件名，不读内容、不判质量，避免把"写得好看"当成"能复跑"）：
  CI      : .github/workflows/* 的数量
  CORPUS  : conformance|vectors|testdata|cases|fixtures 目录下的 .json/.yml/.yaml/.txt/.cbor 件数
  ENTRY   : 根级一键入口（Makefile / reproduce* / replay* / verify* / run.sh / justfile / taskfile）
  SUMS    : 哈希清单（SHA256SUMS* / MANIFEST* / checksums* / *.sha256）
得分 0–4：四项各 1 分。只报到手的事实，不推断质量。

取数方式：git clone --filter=blob:none --depth 1 --no-checkout（只拉提交与树，不拉文件内容），
再 git ls-tree -r。匿名可用，不吃 GitHub API 配额（配额已耗尽时这是唯一稳妥通道）。
"""
import argparse, datetime, json, re, shutil, subprocess, sys
from pathlib import Path

REPOS = [
    ("uibc-core(我方)", "https://github.com/zhaoxinghua09-cell/uibc-core", "main"),
    ("aikr(我方)", "https://github.com/w3c-cg/aikr", "main"),
    ("emilia-protocol", "https://github.com/emiliaprotocol/emilia-protocol", "main"),
    ("agent-passport-system", "https://github.com/aeoess/agent-passport-system", "main"),
    ("agent2agent-auth-framework", "https://github.com/PieterKas/agent2agent-auth-framework", "main"),
    ("minority-prophet", "https://github.com/Silentpartnercoding/minority-prophet", "main"),
    ("atn-prototype", "https://github.com/e-somoza/atn-prototype", "main"),
    ("authzen(OpenID)", "https://github.com/openid/authzen", "main"),
    ("ccf(Microsoft)", "https://github.com/microsoft/ccf", "main"),
    ("veraison", "https://github.com/veraison/veraison", "main"),

    ("spiffe/spire", "https://github.com/spiffe/spire", "main"),
    ("sigstore", "https://github.com/sigstore/sigstore", "main"),
    ("in-toto attestation", "https://github.com/in-toto/attestation", "main"),
    ("hyperledger/aries", "https://github.com/hyperledger/aries", "main"),

    # The one row that used to carry no address: on 2026-12-01 the receipt said
    # url=null for the third-party vector set that scored 4/4 - i.e. the single
    # competitor beating us was the one nobody else could re-measure. Found by
    # anonymous search on 2026-12-02; measured head 3b6f8032cb8a, score 4.
    ("ccs-vectors(第三方: 守规向量集)", "https://github.com/DSHCorrectover/ccs-conformance-vectors", "main"),
]

CI = re.compile(r"^\.github/workflows/[^/]+\.(yml|yaml)$")
CORPUS = re.compile(r"^(conformance|vectors|testdata|cases|fixtures)/", re.I)
CORPUS_EXT = re.compile(r"\.(json|yml|yaml|txt|cbor)$", re.I)
SUMS = re.compile(r"(^|/)(SHA256SUMS[^/]*|MANIFEST[^/]*|checksums[^/]*|[^/]*\.sha256)$", re.I)
ENTRY = re.compile(r"^(Makefile|makefile|justfile|Justfile|Taskfile[^/]*|reproduce[^/]*|replay[^/]*|verify[^/]*|run\.sh|run\.py|[^/]*\.sh)$")


def clone(url, ref, dst):
    """Clone into `dst`, never into a directory that a previous run left locked.

    Windows keeps a handle on .git/objects/pack for a moment after a clone, and
    a plain rmtree then raised PermissionError - which turned a measurable row
    into status=ERROR. Third Windows-path defect in this project; the fix is to
    tolerate the stale directory and clone beside it instead of giving up.
    """
    if Path(dst).exists():
        shutil.rmtree(dst, ignore_errors=True)
    if Path(dst).exists():
        dst = Path(str(dst) + "-" + datetime.datetime.now().strftime("%H%M%S%f"))
    r = subprocess.run(["git", "clone", "--filter=blob:none", "--depth", "1", "--no-checkout", "-q",
                        "-b", ref, url, str(dst)], capture_output=True, text=True, timeout=300)
    return r.returncode == 0, (r.stderr or "").strip().splitlines()[-1:] or [""], dst


def measure(url, ref, dst):
    if not (url or "").strip():
        # Nothing to clone: this is not a 0, it is "not measured" - a row we
        # cannot open must never carry a number a reader could compare with one
        # that was actually measured.
        return {"status": "NO_PUBLIC_ADDRESS", "score": None,
                "note": "no public address recorded for this row"}
    ok, err, dst = clone(url, ref, dst)
    if not ok:
        # Same rule on the other side: a failed clone is a network/environment
        # fact, not evidence that the repo lacks CI, corpus or entry scripts.
        return {"status": "NOT_REACHABLE", "score": None, "note": err[0][:120]}
    r = subprocess.run(["git", "-C", str(dst), "ls-tree", "-r", "--name-only", "HEAD"],
                       capture_output=True, text=True, timeout=180)
    files = [f for f in r.stdout.splitlines() if f.strip()]
    ci = [f for f in files if CI.match(f)]
    corpus = [f for f in files if CORPUS.match(f) and CORPUS_EXT.search(f)]
    sums = [f for f in files if SUMS.search(f)]
    entry = [f for f in files if ENTRY.match(f) and not f.lower().endswith((".html", ".md", ".txt", ".json"))]
    sha = subprocess.run(["git", "-C", str(dst), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    score = sum([1 if ci else 0, 1 if corpus else 0, 1 if entry else 0, 1 if sums else 0])
    return {"status": "OK", "head": sha[:12], "files": len(files),
            "ci": len(ci), "corpus": len(corpus), "entry": entry[:4], "sums": sums[:3],
            "score": score, "corpus_sample": corpus[:3]}


def gate_rows(rows):
    """Any row that mixes a number with an unmeasured state is a false green.

    History (2026-12-01 receipt): the third-party vector set that scored 4/4
    carried `url: null` - the one competitor ahead of us was the one nobody
    could re-open. A number next to an empty address reads as a measurement
    and is not one, so the gate refuses the pair in both directions.
    """
    bad = []
    for r in rows:
        name = r.get("name") or r.get("url") or "<unnamed>"
        status = r.get("status")
        score = r.get("score")
        url = (r.get("url") or "").strip()
        if status != "NO_PUBLIC_ADDRESS" and not url:
            bad.append(f"{name}: no url recorded (score={score})")
        if score is not None and status != "OK":
            bad.append(f"{name}: score={score} with status={status} (only OK rows may carry a score)")
        if score is None and status == "OK":
            bad.append(f"{name}: status=OK but no score")
        if score is not None and not (isinstance(score, int) and 0 <= score <= 4):
            bad.append(f"{name}: score={score} outside 0..4")
    return bad


def run_date() -> str:
    """The date comes from the clock, not from the author.

    A literal here meant every re-run re-labelled itself 2026-12-01: the table
    looked refreshed while claiming the day it was written. Same defect family as
    the baked interpreter path in .githooks/pre-push.
    """
    return datetime.date.today().isoformat()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="receipts/可复跑性_20261201.json")
    ap.add_argument("--work", default="work/repro_axis")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--gate", help="check an existing receipt: refuse a score that sits next to an unmeasured state")
    a = ap.parse_args()

    if a.gate:
        doc = json.loads(Path(a.gate).read_text(encoding="utf-8"))
        rows = doc.get("rows", [])
        bad = gate_rows(rows)
        for line in bad:
            print("VIOLATION " + line)
        print(f"gate: {len(rows)} rows, {len(bad)} violations -> {'FAIL' if bad else 'PASS'}")
        sys.exit(2 if bad else 0)

    if a.selftest:
        # 投毒自测：构造四个假仓的文件清单，验证判据会不会红/绿
        cases = [
            ([".github/workflows/ci.yml"], "conformance/v1.json", "Makefile", "SHA256SUMS", 4),
            ([], "docs/x.json", "README.md", "", 0),
            (["README.md"], "", "", "", 0),
            ([".github/workflows/a.yaml"], "vectors/1.json", "", "checksums.txt", 3),
        ]
        passed = 0
        for lst, corpus, entry, sums, want in cases:
            files = list(lst) + ([corpus] if corpus else []) + ([entry] if entry else []) + ([sums] if sums else [])
            got = sum([1 if [f for f in files if CI.match(f)] else 0,
                       1 if [f for f in files if CORPUS.match(f) and CORPUS_EXT.search(f)] else 0,
                       1 if [f for f in files if ENTRY.match(f)] else 0,
                       1 if [f for f in files if SUMS.search(f)] else 0])
            if got == want:
                passed += 1
            print(f"{'PASS' if got == want else 'FAIL'}  want={want} got={got}  {files}")
        print(f"selftest {passed}/{len(cases)}")
        sys.exit(0 if passed == len(cases) else 2)

    work = Path(a.work); work.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, url, ref in REPOS:
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower())[:24]
        try:
            m = measure(url, ref, work / slug)
        except Exception as e:
            m = {"status": "ERROR", "note": f"{type(e).__name__}: {e}"[:120]}
        m.update({"name": name, "url": url, "ref": ref})
        rows.append(m)
        print(f"{m.get('status'):12} {name:26} score={m.get('score')} files={m.get('files')} ci={m.get('ci')} corpus={m.get('corpus')} sums={len(m.get('sums', []))}")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"kind": "repro_axis", "date": run_date(),
                                       "measured_at_utc": datetime.datetime.now(datetime.timezone.utc)
                                       .strftime("%Y-%m-%dT%H:%M:%SZ"),
                                       "rule": "四项各 1 分，只看文件名，不判质量",
                                       "operator_class": "same_operator_dry_run",
                                       "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    ok_rows = [r for r in rows if r.get("status") == "OK"]
    print(f"\nmeasured {len(ok_rows)}/{len(rows)} → {a.out}")


if __name__ == "__main__":
    main()
