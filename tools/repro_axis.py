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
import argparse, datetime, hashlib, json, re, shutil, subprocess, sys, time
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

    # Round 68 found this while searching the five rows that had never been searched;
    # round 69 scored it outside the pipeline (1/4: five CI workflows, no corpus
    # directory at the four names, no root entry, no digest manifest) and said the
    # number was not comparable because it was taken alone. Round 72 registered it,
    # so it is now measured in the same pass as everyone else.
    ("useorgx", "https://github.com/useorgx/orgx-mcp", "main"),

    # Round 73 searched for peers that had never entered the set. Two repos came back with
    # an address and a schema of their own:
    #   useorgx/agent-work-receipt - the receipt schema, validator and offline verifier
    #   vaaraio/vaara               - recomputable decision receipts with per-profile
    #                                 conformance vectors and checkers that import no issuer
    # A third, arc-protocol, is on PyPI with 58 tests but its repository address did not
    # resolve, so it is not on record: no address means no row.
    ("useorgx/agent-work-receipt", "https://github.com/useorgx/agent-work-receipt", "main"),
    ("vaara", "https://github.com/vaaraio/vaara", "main"),

    # Round 79 went back to the four rows that had never had an address.
    #   scvd was "no public address recorded" -> found: its own description says
    #        "signed-offer and receipt checks ... settlement attestations ... Bitcoin-anchored
    #        observation corpus", so it is the same class of object as us and measurable.
    #   duvera: GitHub search returns 20 repos, none of them the product; what the web shows is
    #        a hosted gateway (app.duvera...), not a source repository. Stays unresolved.
    #   uibc-bench / UIBC/vectors: searching "uibc" returns only our own two repos plus unrelated
    #        names - the recorded reason ("internal, never published") now has a second witness.
    ("scvd", "https://github.com/seancrecord/scvd-general-store-repo", "main"),

    # Round 79 also picked up a peer the round-73 sweep did not return: attestlayer (npm) /
    # dev-prathap/ATTEST - "Decide / Gate / Verify / Attest", a ledger with a hash chain and
    # two SDKs that verify each other's ledgers. Its own claim is the same shape as aikr's.
    ("ATTEST(attestlayer)", "https://github.com/dev-prathap/ATTEST", "main"),

    # Round 81 recorded twelve objects as found-in-space and not measured, in
    # docs/candidate-queue.json with a 30-day limit. Round 82 measures them, which is
    # what the queue was for: the sharpest one, aer-1, was invisible to the GitHub
    # repository search for twelve rounds because it is on GitLab.
    ("aer-1(gitlab)", "https://gitlab.com/rambozambodotdev/aer1", "main"),
    ("agent-receipt-verify", "https://github.com/holistis/agent-receipt-verify", "main"),
    ("agentreceipt", "https://github.com/Ayushpund/agentreceipt", "main"),
    ("agent-receipt-kit", "https://github.com/lkopietz3-byte/agent-receipt-kit", "main"),
    ("receiptchain", "https://github.com/CloudCorpRecords/receiptchain", "main"),
    ("getstub/recipes", "https://github.com/getstub/recipes", "main"),
    ("sar-sdk", "https://github.com/xmandate-ai/sar-sdk", "main"),
    ("sar-envelope", "https://github.com/nutstrut/sar-envelope", "main"),
    ("aptos-inference-sdk", "https://github.com/aptos-labs/aptos-inference-sdk-ts", "main"),
    ("GRC_Claw", "https://github.com/AAH20/GRC_Claw", "main"),
    ("credo-ts-internal", "https://github.com/VeriDID/credo-ts-internal", "main"),
    ("credo-ts(OpenWallet)", "https://github.com/openwallet-foundation/credo-ts", "main"),
    # Round 82 walked six package shelves (crates.io, NuGet, RubyGems, GitLab, Maven, Codeberg)
    # and found 65 packages naming 14 repositories. None of them was measured; they lived in a
    # ledger on one machine. Being on this list says only that they exist, produce something
    # receipt-shaped, and can now be scored by anyone who clones them - the scores below are what
    # the four shapes say, not a verdict on the work.
    ("pask-workspace", "https://github.com/wilder-robotics/pask-workspace", "main"),
    ("pipelock", "https://github.com/pipelab-org/pipelock", "main"),
    ("runx", "https://github.com/runxhq/runx", "main"),
    ("macp-runtime", "https://github.com/multiagentcoordinationprotocol/macp-runtime", "main"),
    ("SBO3L-ethglobal", "https://github.com/B2JK-Industry/SBO3L-ethglobal-openagents-2026", "main"),
    ("swt3-ai", "https://github.com/tenova-labs/swt3-ai", "main"),
    ("nearai/inference-sdk", "https://github.com/nearai/inference-sdk", "main"),
    ("life-after-code", "https://gitlab.com/nobanks-lab/life-after-code", "main"),
    ("zambo/langchain", "https://gitlab.com/rambozambodotdev/zambo-langchain-starter", "main"),
    ("zambo/crewai", "https://gitlab.com/rambozambodotdev/zambo-crewai-starter", "main"),
    ("zambo/claude-marketplace", "https://gitlab.com/rambozambodotdev/zambo-claude-marketplace", "main"),
    ("zambo/proofstack-binance", "https://gitlab.com/rambozambodotdev/hackathon-blitz-proofstack-binance", "main"),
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
    # -c http.lowSpeedLimit/Time: a clone that stalls at a few bytes per second
    # otherwise sits until the 300 s kill, and 15 of those turn a five-minute
    # reading into an hour. Abort and let the ssh fallback take the row.
    r = subprocess.run(["git", "-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=25",
                        "clone", "--filter=blob:none", "--depth", "1", "--no-checkout", "-q",
                        "-b", ref, url, str(dst)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    return r.returncode == 0, (r.stderr or "").strip().splitlines()[-1:] or [""], dst


def ssh_url(url):
    """"https://github.com/o/r" -> "ssh://git@github.com/o/r.git" (None if not github)."""
    m = re.match(r"https://github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$", (url or "").strip())
    return f"ssh://git@github.com/{m.group(1)}/{m.group(2)}.git" if m else None


HTTPS_TROUBLE = re.compile(r"443|Connection was reset|expected flush|Recv failure|Could not resolve")
# The host answered: this is not ours to read (private, deleted, or renamed away).
NO_REPO = re.compile(r"could not read Username|Authentication failed|Repository not found|not found|does not appear to be a git repository")


def measure(url, ref, dst):
    if not (url or "").strip():
        # Nothing to clone: this is not a 0, it is "not measured" - a row we
        # cannot open must never carry a number a reader could compare with one
        # that was actually measured.
        return {"status": "NO_PUBLIC_ADDRESS", "score": None,
                "note": "no public address recorded for this row"}
    ok, err, dst = clone(url, ref, dst)
    via = "https"
    # A single failed attempt is a transport fact, not a property of the repository: the same
    # address answered ls-remote minutes before and after. Retry before concluding anything.
    ATTEMPTS = 3
    attempt = 1
    while not ok and attempt < ATTEMPTS and not NO_REPO.search(" ".join(err)):
        time.sleep(4 * attempt)
        attempt += 1
        ok, err, dst = clone(url, ref, dst)
    if not ok and HTTPS_TROUBLE.search(" ".join(err)):
        # On this host github.com:443 resets intermittently while ssh:22 stays up.
        # Falling back to ssh keeps the reading about the repository, not about the
        # transport; which one carried it is recorded so a reader can discount it.
        alt = ssh_url(url)
        if alt:
            ok2, err2, dst2 = clone(alt, ref, dst)
            if ok2:
                ok, dst, via = True, dst2, "ssh"
            else:
                err = err2
    if not ok:
        # Same rule on the other side: a failed clone is a network/environment
        # fact, not evidence that the repo lacks CI, corpus or entry scripts. But "we could
        # not open it" has two very different causes, and a row that does not say which one
        # is a row a reader will over-read.
        cls = "no_public_repo" if NO_REPO.search(" ".join(err)) else "transport"
        return {"status": "NOT_REACHABLE", "score": None, "note": err[0][:120],
                "failure_class": cls, "attempts": attempt}
    r = subprocess.run(["git", "-C", str(dst), "ls-tree", "-r", "--name-only", "HEAD"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    files = [f for f in r.stdout.splitlines() if f.strip()]
    ci = [f for f in files if CI.match(f)]
    corpus = [f for f in files if CORPUS.match(f) and CORPUS_EXT.search(f)]
    sums = [f for f in files if SUMS.search(f)]
    entry = [f for f in files if ENTRY.match(f) and not f.lower().endswith((".html", ".md", ".txt", ".json"))]
    sha = subprocess.run(["git", "-C", str(dst), "rev-parse", "HEAD"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()
    score = sum([1 if ci else 0, 1 if corpus else 0, 1 if entry else 0, 1 if sums else 0])
    return {"status": "OK", "head": sha[:12], "files": len(files), "via": via,
            "ci": len(ci), "corpus": len(corpus), "entry": entry[:4], "sums": sums[:3],
            "score": score, "corpus_sample": corpus[:3]}


def canonical_rows(rows):
    return json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def rows_digest(rows):
    return hashlib.sha256(canonical_rows(rows).encode("utf-8")).hexdigest()


def tool_digest(path=None):
    """sha256 of this tool's own source, newlines normalised before hashing.

    Normalising is not cosmetic: the repository is checked out on Windows with
    CRLF and on the CI runners with LF, so a raw hash would differ by platform
    and the check would red on checkout style, not on content. Third time this
    project has been bitten by "same bytes on one machine, different on another".
    """
    p = Path(path or __file__)
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def verify_provenance(doc, tool_path=None):
    """A reading has to name the ruler that produced it.

    The gate (--gate) checks *consistency*: no number next to an unmeasured row.
    It cannot tell a number produced by this tool from a number somebody typed,
    and it cannot tell whether the ruler has been changed since. So the snapshot
    carries two hashes: the rows (canonicalised) and the tool source. Editing a
    score breaks the first; editing the ruler breaks the second.
    """
    bad = []
    prov = doc.get("provenance")
    if not isinstance(prov, dict):
        return ["no provenance block: this snapshot does not say who produced it"]
    if prov.get("rows_sha256") != rows_digest(doc.get("rows", [])):
        bad.append("rows_sha256 does not match the rows: a number was edited by hand")
    if prov.get("tool_sha256") != tool_digest(tool_path):
        bad.append("tool_sha256 does not match tools/repro_axis.py: the ruler changed after the reading")
    if prov.get("rows") != len(doc.get("rows", [])):
        bad.append("provenance.rows disagrees with the row count")
    return bad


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
    ap.add_argument("--verify-provenance", metavar="SNAPSHOT",
                    help="check that a snapshot's rows and its ruler are the ones that produced it")
    ap.add_argument("--tool", metavar="RULER",
                    help="with --verify-provenance: verify against this ruler file, not the current one "
                         "(an archived snapshot was measured by an archived ruler)")
    a = ap.parse_args()

    if a.verify_provenance:
        doc = json.loads(Path(a.verify_provenance).read_text(encoding="utf-8"))
        bad = verify_provenance(doc, a.tool)
        for line in bad:
            print("PROVENANCE " + line)
        print(f"provenance: {len(doc.get('rows', []))} rows -> {'FAIL' if bad else 'PASS'}")
        sys.exit(2 if bad else 0)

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
    doc = {"kind": "repro_axis", "date": run_date(),
           "measured_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "rule": "四项各 1 分，只看文件名，不判质量",
           "operator_class": "same_operator_dry_run",
           "rows": rows,
           "provenance": {"tool": "tools/repro_axis.py",
                          "tool_sha256": tool_digest(),
                          "rows_sha256": rows_digest(rows),
                          "rows": len(rows),
                          "note": "self-hashed, not signed: it catches a hand-edited number and a "
                                  "ruler changed after the reading; it does not stop a determined forger"}}
    Path(a.out).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    ok_rows = [r for r in rows if r.get("status") == "OK"]
    print(f"\nmeasured {len(ok_rows)}/{len(rows)} → {a.out}")


if __name__ == "__main__":
    main()
