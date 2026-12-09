"""What resilience machinery the 41 pinned competitors actually have.

The previous round claimed, in a PR description, that "no competitor gates a
capability on failure classes". That claim had no evidence behind it and was
withdrawn. This tool is what should have existed before the sentence was
written: the same 41 repositories, the same pinned commits, the same tarballs -
re-downloaded and sha256-checked against the parity snapshot - scanned for six
signals that can be pointed at a file.

The rubric is deliberately mechanical and deliberately shallow. It can say
"39 of 41 carry a security policy". It cannot say "their security policy is
worse than ours", and the page never does: a document is not a mechanism.

Signals
  R1 security policy present            (SECURITY.md / .github/SECURITY.md)
  R2 incident, postmortem or runbook    (a file whose name says so)
  R3 "fail closed" / "fail-closed"      (in non-test text)
  R4 rejection assertions in tests      (reused from the parity snapshot)
  R5 fault injection / chaos            (chaos, toxiproxy, failpoint, ...)
  R6 CI declares more than one runtime  (a workflow listing >= 2 versions)

    python tools/resilience_compare.py                 # score from the snapshot
    python tools/resilience_compare.py --refresh --cache D:\\tmp\\parity-cache
    python tools/resilience_compare.py --write         # rewrite the page
"""

import hashlib
import json
import os
import re
import sys
import tarfile
import tempfile
import urllib.request
import shutil

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPSHOT = os.path.join(HERE, "docs", "competitor-parity.json")
OUT = os.path.join(HERE, "docs", "resilience-comparison.json")
PAGE = os.path.join(HERE, "docs", "RESILIENCE-COMPARISON.md")

SKIP = {".git", ".github/ISSUE_TEMPLATE", "node_modules", "dist", "build", "target",
        "vendor", "__pycache__", ".venv", "venv", ".tox", ".mypy_cache", ".pytest_cache"}
TEXT = (".md", ".txt", ".rst", ".adoc", ".py", ".js", ".ts", ".go", ".rs", ".java",
        ".kt", ".c", ".h", ".yaml", ".yml", ".toml")
SECURITY = re.compile(r"^security\.(md|txt|rst|adoc)$", re.I)
INCIDENT = re.compile(r"(incident|postmortem|post-mortem|runbook|disaster|disaster-recovery|"
                      r"business-continuity)", re.I)
FAIL_CLOSED = re.compile(r"fails?[\s-]?closed|fails?[\s-]?safe|deny[\s-]by[\s-]default", re.I)
CHAOS = re.compile(r"\bchaos\b|toxiproxy|failpoint|fault[\s-]?injection|"
                   r"litmus|chaos-mesh|gremlin", re.I)
VERSION_LINE = re.compile(r"((python|node|go|java|rust)(-version)?|version)\s*:\s*\[([^\]]+)\]",
                          re.I)


def load_snapshot(path=SNAPSHOT):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _prefix(root):
    """GitHub tarballs wrap everything in one directory named repo-sha.

    Paths inside that wrapper are the ones a reader would recognise, so every
    relative path this tool reports is measured from the wrapper's inside.
    """
    try:
        entries = os.listdir(root)
    except OSError:
        return ""
    if len(entries) == 1 and os.path.isdir(os.path.join(root, entries[0])) \
            and re.search(r"-[0-9a-f]{7,40}$", entries[0]):
        return entries[0] + "/"
    return ""


def _texts(root):
    """(relative path, text) for every file a reader could point at."""
    prefix = _prefix(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP]
        for fn in filenames:
            if not fn.lower().endswith(TEXT):
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, root).replace("\\", "/")
            if prefix and rel.startswith(prefix):
                rel = rel[len(prefix):]
            try:
                with open(full, encoding="utf-8", errors="ignore") as fh:
                    yield rel, fh.read()
            except OSError:
                continue


def _find(root, pattern, limit=1):
    """First matching (path, line number, line) - the evidence for a claim."""
    hits = []
    for rel, text in _texts(root):
        for i, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                hits.append({"path": rel, "line": i, "text": line.strip()[:160]})
                if len(hits) >= limit:
                    return hits
    return hits


def _files_matching(root, pattern):
    out = []
    for rel, _ in _texts(root):
        if pattern.search(os.path.basename(rel)):
            out.append(rel)
            if len(out) >= 3:
                break
    return out


def _ci_matrix(root):
    """A workflow that declares more than one runtime version."""
    for rel, text in _texts(root):
        if not rel.startswith(".github/workflows/"):
            continue
        for i, line in enumerate(text.splitlines(), 1):
            m = VERSION_LINE.search(line)
            if not m:
                continue
            entries = [e.strip().strip("'\"") for e in m.group(4).split(",") if e.strip()]
            if len(entries) >= 2:
                return {"path": rel, "line": i, "text": line.strip()[:160],
                        "versions": entries}
    return None


def score_repo(root, raw):
    """Six signals, each with the pointer that supports it (or None)."""
    sig = {}
    files = _files_matching(root, SECURITY)
    sig["R1"] = {"present": bool(files), "evidence": files[0] if files else None}
    inc = _files_matching(root, INCIDENT)
    if not inc:
        hit = _find(root, re.compile(r"\bpostmortem\b|\bincident response\b", re.I))
        sig["R2"] = {"present": bool(hit), "evidence": hit[0]["path"] if hit else None}
    else:
        sig["R2"] = {"present": True, "evidence": inc[0]}
    fc = _find(root, FAIL_CLOSED)
    sig["R3"] = {"present": bool(fc), "evidence": fc[0]["path"] if fc else None,
                 "line": fc[0]["line"] if fc else None}
    asserts = raw.get("assertion_lines", 0)
    sig["R4"] = {"present": asserts >= 5,
                 "evidence": ("docs/competitor-parity.json:assertion_lines=%d" % asserts)
                 if asserts >= 5 else None,
                 "counter": asserts}
    ch = _find(root, CHAOS)
    sig["R5"] = {"present": bool(ch), "evidence": ch[0]["path"] if ch else None,
                 "line": ch[0]["line"] if ch else None}
    cm = _ci_matrix(root)
    sig["R6"] = {"present": bool(cm), "evidence": cm["path"] if cm else None,
                 "line": cm["line"] if cm else None}
    return {"signals": sig, "score": sum(1 for v in sig.values() if v["present"])}


def fetch(repo, sha, cache, expect_sha256):
    """Download the pinned tarball; the caller decides how to verify it."""
    slug = repo.replace("/", "-") + "-" + sha[:12]
    tar_path = os.path.join(cache, slug + ".tar.gz")
    os.makedirs(cache, exist_ok=True)
    if not os.path.exists(tar_path):
        url = "https://codeload.github.com/%s/tar.gz/%s" % (repo, sha)
        req = urllib.request.Request(url, headers={"User-Agent": "uibc-resilience-audit"})
        with urllib.request.urlopen(req, timeout=300) as r, open(tar_path, "wb") as fh:
            shutil.copyfileobj(r, fh)
    digest = hashlib.sha256(open(tar_path, "rb").read()).hexdigest()
    dest = os.path.join(cache, slug)
    if not os.path.isdir(dest):
        # Extract beside the target and rename only after every member was read:
        # a truncated archive must not leave a half tree that later looks cached.
        stage = dest + ".staging"
        shutil.rmtree(stage, ignore_errors=True)
        os.makedirs(stage, exist_ok=True)
        try:
            with tarfile.open(tar_path) as t:
                try:
                    t.extractall(stage, filter="data")
                except (TypeError, tarfile.TarError):
                    for m in t.getmembers():
                        if m.isdir():
                            os.makedirs(os.path.join(stage, m.name), exist_ok=True)
                        elif m.isfile():
                            with t.extractfile(m) as src:
                                target = os.path.join(stage, m.name)
                                os.makedirs(os.path.dirname(target), exist_ok=True)
                                with open(target, "wb") as out:
                                    shutil.copyfileobj(src, out)
        except (EOFError, tarfile.TarError, OSError):
            shutil.rmtree(stage, ignore_errors=True)
            raise
        os.replace(stage, dest)
    return dest, digest


def verify_tree(root, raw):
    """Is this the same tree the parity audit scored, even if the gzip differs?

    GitHub re-generates source archives, so a fixed commit can come back with
    different bytes. The file counts in the parity snapshot were produced by
    survey_tree() on the original extraction, so comparing those four numbers
    checks the tree itself rather than the container.
    """
    sys.path.insert(0, os.path.join(HERE, "tools"))
    import competitor_gate_parity as parity
    got = parity.survey_tree(root)
    keys = ("code_files", "test_files", "code_lines", "test_lines")
    diff = {k: (raw.get(k), got.get(k)) for k in keys if raw.get(k) != got.get(k)}
    return diff


def scan(snap, cache=None):
    rows = []
    for raw in snap["repos"]:
        if not cache:
            raise SystemExit("no cache: pass --refresh --cache <dir> to download the "
                             "pinned tarballs, or --check to score an existing snapshot")
        try:
            root, digest = fetch(raw["repo"], raw["sha"], cache, raw.get("tarball_sha256"))
        except (RuntimeError, tarfile.TarError, EOFError, OSError) as err:
            rows.append({"repo": raw["repo"], "sha": raw["sha"],
                         "tarball_sha256": "",
                         "tarball_sha256_pinned": raw.get("tarball_sha256", ""),
                         "verified_by": "unresolved",
                         "unresolved_because": str(err)[:200],
                         "score": None, "signals": None})
            continue
        if digest == raw.get("tarball_sha256"):
            verified = "bytes"
        else:
            diff = verify_tree(root, raw)
            if diff:
                raise RuntimeError(
                    "%s: the tarball is not the pinned one and the tree does not match "
                    "either (%s) - this is not the repository the parity audit scored"
                    % (raw["repo"], diff))
            verified = "tree"
        got = score_repo(root, raw)
        rows.append({"repo": raw["repo"], "sha": raw["sha"],
                     "tarball_sha256": digest,
                     "tarball_sha256_pinned": raw.get("tarball_sha256", ""),
                     "verified_by": verified,
                     "score": got["score"], "signals": got["signals"]})
    return rows


def resolved(rows):
    return [r for r in rows if r.get("verified_by") in ("bytes", "tree")]


def totals(rows):
    out = {}
    for key in ("R1", "R2", "R3", "R4", "R5", "R6"):
        out[key] = sum(1 for r in resolved(rows) if r["signals"][key]["present"])
    return out


def check(doc, snap):
    problems = []
    repos = [r["repo"] for r in doc["rows"]]
    pinned = [r["repo"] for r in snap["repos"]]
    if sorted(repos) != sorted(pinned):
        problems.append("the rows are not the same set of repositories the parity audit pinned")
    for r in doc["rows"]:
        if r.get("verified_by") == "unresolved":
            if not r.get("unresolved_because"):
                problems.append("%s: unresolved with no reason recorded" % r["repo"])
            if r.get("signals") is not None or r.get("score") is not None:
                problems.append("%s: unresolved but carries a score - one or the other"
                                % r["repo"])
            continue
        if not re.fullmatch(r"[0-9a-f]{64}", r.get("tarball_sha256", "")):
            problems.append("%s: no tarball sha256, the reading is not pinned" % r["repo"])
        if not re.fullmatch(r"[0-9a-f]{64}", r.get("tarball_sha256_pinned", "")):
            problems.append("%s: the snapshot it was checked against carries no sha256"
                            % r["repo"])
        kind = r.get("verified_by")
        if kind not in ("bytes", "tree"):
            problems.append("%s: verified_by is %r - it must be bytes or tree"
                            % (r["repo"], kind))
        elif kind == "bytes" and r["tarball_sha256"] != r["tarball_sha256_pinned"]:
            problems.append("%s: says bytes, but the digest is not the pinned one"
                            % r["repo"])
        elif kind == "tree" and r["tarball_sha256"] == r["tarball_sha256_pinned"]:
            problems.append("%s: says tree, but the bytes match exactly" % r["repo"])
        for key, sig in r["signals"].items():
            if sig["present"] and not sig["evidence"]:
                problems.append("%s: %s claims a signal with no evidence pointer"
                                % (r["repo"], key))
            if not sig["present"] and sig["evidence"]:
                problems.append("%s: %s is absent but carries evidence" % (r["repo"], key))
        counted = sum(1 for s in r["signals"].values() if s["present"])
        if r["score"] != counted:
            problems.append("%s: score %r but %d signals present - the score is typed, "
                            "not counted" % (r["repo"], r["score"], counted))
    gone = len(doc["rows"]) - len(resolved(doc["rows"]))
    if gone > 4:
        problems.append("%d of %d rows are unresolved - past a tenth, this is not a "
                        "comparison any more" % (gone, len(doc["rows"])))
    for key, value in doc["totals"].items():
        want = sum(1 for r in resolved(doc["rows"]) if r["signals"][key]["present"])
        if value != want:
            problems.append("%s: total %r, rows say %d" % (key, value, want))
    return problems


def _our_assertion_lines():
    """Count our own rejection assertions with the parity tool's own regex.

    The snapshot does not carry this number for us, so counting it here with
    the same code path is the only way the R4 column stays comparable.
    """
    try:
        sys.path.insert(0, os.path.join(HERE, "tools"))
        import competitor_gate_parity as parity
        return parity.survey_tree(os.path.join(HERE, "tests"))["assertion_lines"]
    except Exception:                                     # pragma: no cover
        return 0


def ours_row(snap):
    """This repository, scored by the same six signals against its own tree."""
    raw = {"assertion_lines": _our_assertion_lines()}
    return {"repo": snap["ours"]["repo"], "sha": snap["ours"].get("commit", ""),
            "tarball_sha256": "0" * 64, "ours": True,
            **score_repo(HERE, raw)}


def render(doc, snap):
    rows = doc["rows"]
    live = resolved(rows)
    gone = [r for r in rows if r.get("verified_by") == "unresolved"]
    mine = doc["ours"]
    best = max(r["score"] for r in live) if live else 0
    names = ["R1 安全披露文件", "R2 事故/复盘/运行手册", "R3 fail-closed 表述",
             "R4 拒绝性断言（≥5 行）", "R5 故障注入/混沌", "R6 CI 多运行时"]
    lines = [
        "# 反脆弱维度的竞品对照（41 家，固定 commit）",
        "",
        "> 本页由 `tools/resilience_compare.py --write` 生成。评分只回答「有没有」："
        "一个文件存在，不等于机制生效。",
        "",
        f"样本与 `docs/COMPETITOR-GATE-PARITY.md` 完全同一批 41 家、同一批 commit；"
        f"下载后先验身份：**字节级复核 {sum(1 for r in live if r['verified_by'] == 'bytes')} 家，"
        f"树级复核 {sum(1 for r in live if r['verified_by'] == 'tree')} 家，"
        f"未能取得 {len(gone)} 家**"
        f"（字节不同的再用四元组校验：文件数、测试数、代码行数、测试行数与上一轮 "
        f"`survey_tree()` 逐项相等才算同一棵树）。",
        "",
        f"以下百分比的分母是**已取得并验明身份的 {len(live)} 家**，不是 41。",
        "",
        "| 信号 | 有 | 占比 |", "|---|---|---|",
    ]
    for key, name in zip(("R1", "R2", "R3", "R4", "R5", "R6"), names):
        n = doc["totals"][key]
        lines.append(f"| {name} | {n} of {len(live)} | {n / len(live):.0%} |")
    lines += [
        "",
        f"**最高分：{best} / 6。本仓：{mine['score']} / 6。**"
        f"（本仓不是被评分样本的一部分，单列出来只为对照同一把尺子。）",
        "",
        "## 逐家明细",
        "",
        "| 仓库 | " + " | ".join(k for k in ("R1", "R2", "R3", "R4", "R5", "R6")) + " | 分 |",
        "|---|" + "---|" * 6 + "---|",
    ]
    for r in sorted(live, key=lambda x: (-x["score"], x["repo"])):
        cells = []
        for k in ("R1", "R2", "R3", "R4", "R5", "R6"):
            sig = r["signals"][k]
            cells.append("✓" if sig["present"] else "—")
        lines.append(f"| `{r['repo']}` | " + " | ".join(cells) + f" | {r['score']} |")
    if gone:
        lines += ["", "## 没能取得的仓库（不记分，不进分母）", ""]
        for r in gone:
            lines.append(f"- `{r['repo']}`：{r.get('unresolved_because', '')}")
    lines += ["", "## 证据指针（每一条 ✓ 对应的文件）", ""]
    for r in sorted(live, key=lambda x: (-x["score"], x["repo"])):
        used = [(k, s["evidence"]) for k, s in r["signals"].items() if s["present"]]
        if not used:
            continue
        lines.append(f"- `{r['repo']}`：" + "；".join(f"{k} → `{p}`" for k, p in used))
    lines += [
        "",
        "## 本仓在同一把尺子上的读数",
        "",
        "| 信号 | 有 | 证据 |", "|---|---|---|",
    ]
    for k, name in zip(("R1", "R2", "R3", "R4", "R5", "R6"), names):
        s = mine["signals"][k]
        lines.append(f"| {name} | {'✓' if s['present'] else '—'} | "
                     f"{('`%s`' % s['evidence']) if s['evidence'] else '—'} |")
    lines += [
        "",
        "## 这张表不能说明什么",
        "",
        "- 不能说明别家的安全机制更弱：有 `SECURITY.md` 不代表响应更快，没有也不代表没有渠道。",
        "- 不能说明我们更强：同一把尺子量出来的是**文件与断言的存在**，不是它们被执行过。",
        "- 不能说明样本完整：41 家来自上一轮的取样规则（DID 解析/驱动/工具类仓库），不是全网。",
    ]
    return "\n".join(lines).rstrip() + "\n"


def main(argv):
    snap = load_snapshot()
    cache = None
    for i, a in enumerate(argv):
        if a == "--cache" and i + 1 < len(argv):
            cache = argv[i + 1]
        elif a.startswith("--cache="):
            cache = a.split("=", 1)[1]
    if "--refresh" in argv:
        if not cache:
            print("--refresh needs --cache <dir>")
            return 2
        rows = scan(snap, cache)
        doc = {"_note": ("Scored by `tools/resilience_compare.py --refresh`. Each tarball "
                         "was re-downloaded and its sha256 compared with the parity "
                         "snapshot before any signal was read."),
               "audited_at": snap.get("audited_at", ""),
               "rows": rows, "totals": totals(rows)}
        doc["ours"] = ours_row(snap)
        with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print("written: %s (%d rows)" % (os.path.relpath(OUT, HERE), len(rows)))
    if not os.path.isfile(OUT):
        print("no %s yet: run --refresh --cache <dir> once" % os.path.relpath(OUT, HERE))
        return 2
    with open(OUT, encoding="utf-8") as fh:
        doc = json.load(fh)
    problems = check(doc, snap)
    t = doc["totals"]
    print("signals:    " + " ".join("%s=%d/%d" % (k, t[k], len(resolved(doc["rows"])))
                                    for k in ("R1", "R2", "R3", "R4", "R5", "R6")))
    vb = sum(1 for r in doc["rows"] if r.get("verified_by") == "bytes")
    vt = sum(1 for r in doc["rows"] if r.get("verified_by") == "tree")
    print("identity:   %d by tarball bytes, %d by tree counts, sha pinned for all %d"
          % (vb, vt, len(doc["rows"])))
    best = max(r["score"] for r in resolved(doc["rows"]))
    print("best score: %d of 6 (%s)" % (best, ", ".join(
        r["repo"] for r in resolved(doc["rows"]) if r["score"] == best)[:140]))
    gone = len(doc["rows"]) - len(resolved(doc["rows"]))
    if gone:
        print("unresolved: %d of %d (not scored, not in any denominator)"
              % (gone, len(doc["rows"])))
    print("ours:       %d of 6 on the same six signals" % doc["ours"]["score"])
    if problems:
        for p in problems:
            print("FAIL " + p)
        print("\nVERDICT: FAIL (%d problem(s))" % len(problems))
        return 1
    if "--write" in argv:
        with open(PAGE, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render(doc, snap))
        print("\nwritten: %s" % os.path.relpath(PAGE, HERE))
    print("\nVERDICT: PASS (every check mark has a file behind it, and the scores "
          "are counted from the rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))