"""Competitor gate parity: what can an outsider re-run in the other DID repos?

The three-layer mutation work in this repository is unusual enough that "we do
more than the others" needs a measurement, not an opinion. This tool measures
one thing only: which of five capabilities are visible, in the audited
repository itself, to somebody who clones it.

  D1  rejected document shapes are enumerated and silence is checked
  D2  every bit of the binary message is flipped and classified
  D3  the key-to-address binding is recomputed under mutation
  D4  one exit code across all layers (a gate, not a table)
  D5  the gate itself is proven able to fail

Scoring is deliberately coarse and mechanical:

  0  no evidence in the repository text
  1  point evidence (some assertions, no systematic sweep, no gate)
  2  systematic sweep plus a gate that can fail (this repository only)

Two modes:

  --check     offline. Validates the frozen snapshot, recomputes every score
              from the raw counts, compares the markdown table against the
              snapshot, and confirms this repository's gate still covers the
              three layers. Exit 0 = PARITY OK, 1 = something moved.
  --refresh   network. Re-downloads each audit at its pinned commit, re-runs
              the same counters, rewrites the snapshot, the table and the
              matrix. Any outsider can repeat this byte for byte, given the
              pinned shas in the snapshot.

The counters are keyword counts over the repository text, not judgements.
Absence of a keyword is a lower bound on a competitor's capability, not proof
of absence -- the document says so, and the claim is written to survive it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPSHOT = os.path.join(HERE, "docs", "competitor-parity.json")
DOC = os.path.join(HERE, "docs", "COMPETITOR-GATE-PARITY.md")
SVG = os.path.join(HERE, "docs", "COMPETITOR-GATE-PARITY.svg")
BOARD = os.path.join(HERE, "docs", "parity-board.html")
GATE = os.path.join(HERE, "tools", "mutation_gate.py")
OURS = "zhaoxinghua09-cell/uibc-core"
# The audit may grow; it may not quietly shrink back to the first nine. Anybody
# who wants to remove a repository has to say so in the document.
MIN_REPOS = 41
# 2026-11-26：40 → 41，补上取样里最后一个未评的仓库 walt-id/waltid-identity（330★）。
# 覆盖至此为止：按 repository id 比对，前 40 家之外不存在未评对象。
# A point is only worth something in a repository that asserts anything at all.
# Five real assertion lines is the smallest honest sample this metric can
# see, and it is the same floor the calibration block uses.
ASSERT_FLOOR = 5

PATTERNS = {
    "fuzz": r"\bfuzz(y|er|ing)?\b|libfuzzer|atheris|go-fuzz|jazzer|jqf",
    "mutation_testing": r"\bmutation test(ing)?\b|mutmut|stryker|pitest|cosmic-ray|\bmutant\b",
    "property_based": r"hypothesis|quickcheck|jqwik|fast-check|proptest|property[- ]based",
    "bit_level": r"\bbit-?flip|\bbyte-?flip|bit_position|bitmask",
    "address_derive": r"base58|bs58|deriveAddress|derive_address",
    "exit_code_gate": r"process\.exit\(\s*1|sys\.exit\(\s*1|System\.exit\(\s*[2-9]|os\.exit\(\s*1",
    "reject_assertion": r"\binvalid\b|\bmalformed\b|\bforbidden\b|\breject(s|ed|ion)?\b",
    # D5 used to be a literal 0 for every competitor: not "we searched and found
    # nothing", but "we never searched", printed in the same column as the measured
    # zeros. This counter searches: a negative control that names the gate, the
    # mutation or the injected fault together with the failure it must produce.
    "falsification": (
        r"negative[-_ ]control|inject(?:ed|ing)?[-_ ]false|injected[-_ ]fail|"
        r"(?:^|[^A-Za-z0-9])(?:gate|mutation|mutant|checks?)[^.\n]{0,60}(?:can|must|should)"
        r"[-_ ](?:fail|be[-_ ]caught|be[-_ ]rejected)|expected\s+to\s+fail|"
        r"\b(?:can|must|should)[-_ ]fail|expected[-_ ]failure|xfail\(|"
        r"\bassert\w*[^\n]{0,40}\b(?:gate|mutation)\b[^\n]{0,20}\bfail"
    ),
}

DIMS = (
    ("D1", "rejected document shapes"),
    ("D2", "bit-level message sweep"),
    ("D3", "address binding under mutation"),
    ("D4", "one exit code across layers"),
    ("D5", "the gate is proven able to fail"),
)

SKIP_DIRS = {".git", "node_modules", "dist", "build", "target", ".github", "vendor", "coverage",
             ".pytest_cache", ".ruff_cache", ".mypy_cache", "__pycache__"}
TEST_RE = re.compile(
    r"(^|[\\/])(tests?|spec|__tests__)([\\/]|$)|Test\.java$|test_.*\.py$|"
    r"\.(test|spec)\.(js|ts|mjs|cjs)$|Tests\.java$"
)
CODELIKE = (".java", ".js", ".ts", ".mjs", ".cjs", ".py", ".go", ".rs", ".kt", ".c", ".h",
            ".json", ".yaml", ".yml", ".md")
# A rejection *assertion* is a line that both names a rejected thing and asserts.
# Counting bare words is what makes a keyword metric foolable, so D1 asks for both.
ASSERT_LINE_RE = re.compile(r"\bassert|assertEqual|assertThat|expect\(|require\(|t\.Fatal|t\.Error|Assert\.|fail\(", re.I)


def score_one(raw):
    """Recompute the five scores from raw counters. One place, so --check and
    --refresh cannot drift apart."""
    th = raw["test_hits"]
    nth = raw["nontest_hits"]
    # assertion_lines may be missing in older snapshots; treat as 0 rather than
    # silently passing the D1 floor.
    asserts = raw.get("assertion_lines", 0)
    # Every dimension that costs points is conditioned on the repository actually
    # asserting something. Words in comments are not evidence: the calibration
    # block measures exactly how much a keyword-stuffed tree can earn, and this
    # floor is what keeps that number at zero.
    return {
        "D1": 1 if (th["reject_assertion"] >= 10 and asserts >= ASSERT_FLOOR) else 0,
        "D2": 1 if (th["bit_level"] >= 1 and asserts >= ASSERT_FLOOR) else 0,
        "D3": 1 if (th["address_derive"] >= 1 and asserts >= ASSERT_FLOOR) else 0,
        "D4": 1 if (nth["exit_code_gate"] >= 1 and asserts >= ASSERT_FLOOR) else 0,
        # D5 is the one dimension about the metric itself -- does the repository ship
        # a negative control that requires its gate to fail? It used to be a literal
        # 0 here, which is not a measurement: the table then said "0 of 41" about a
        # search nobody had run. Now it reads the `falsification` counter, under the
        # same assertion floor as every other dimension.
        "D5": 1 if (th["falsification"] >= 1 and asserts >= ASSERT_FLOOR) else 0,
    }


# A published reading must not be taken over its own published copy. The snapshot
# quotes the counters it was computed from, so counting it again makes the number
# depend on the last number -- measured 14 and then 13 on one tree, with nothing
# in between but a re-render. Competitor rows are unaffected: these paths are ours.
SELF_OUTPUTS = frozenset({
    "docs/competitor-parity.json",
    "docs/COMPETITOR-GATE-PARITY.md",
    "docs/COMPETITOR-GATE-PARITY.svg",
    "docs/parity-board.html",
    # Files our own tools rewrite on every re-seal. Their byte content moves for
    # reasons that have nothing to do with this repository's capability, so
    # counting keywords inside them made the snapshot stale on every seal
    # (`nontest_hits.property_based` moved 8 → 9 without a line of real change).
    "docs/outsider-rerun-receipt.json",
    "docs/OUTSIDER-RERUN.md",
    "docs/OUTSIDER-BOARD.html",
    "docs/OUTSIDER-FILES.txt",
    "docs/REFS-DIRECT.md",
    "docs/refs-report.json",
})


def measured_paths(root=None):
    """What this repository's own row is measured over: what a clone checks
    out, minus the files that publish the measurement."""
    tracked = _tracked(root)
    return None if tracked is None else (tracked - SELF_OUTPUTS)


LOCKFILE_NAMES = ("pnpm-lock.yaml", "package-lock.json", "npm-shrinkwrap.json", "yarn.lock")


def lockfile_of(root):
    """The dependency lockfile at the pinned commit, by name and bytes.

    "It ran on the author's machine" is not reproducible; "it ran against these
    exact resolved dependencies" is checkable by anyone who unpacks the same
    tarball. A repository with no lockfile is recorded as none, and the gate
    refuses a record that claims one the tarball does not contain.
    """
    for name in LOCKFILE_NAMES:
        p = os.path.join(root, name)
        if os.path.isfile(p):
            data = open(p, "rb").read()
            return {"name": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    return None


def survey_tree(root, only=None, exclude=None):
    """Count files under root. `only` is a set of repository-relative paths:
    with it the survey sees exactly what a clone would check out, so a cache
    directory on the author's disk cannot move a published number. `exclude`
    drops paths a reading must not feed on (see SELF_OUTPUTS)."""
    compiled = {k: re.compile(v, re.I) for k, v in PATTERNS.items()}
    res = {"code_files": 0, "test_files": 0, "test_lines": 0, "code_lines": 0,
           "test_text_kb": 0, "assertion_lines": 0,
           "test_hits": {k: 0 for k in PATTERNS},
           "nontest_hits": {k: 0 for k in PATTERNS},
           "test_hit_examples": {k: [] for k in PATTERNS}}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if not fn.lower().endswith(CODELIKE):
                continue
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, root).replace("\\", "/")
            if only is not None and rel not in only:
                continue
            if exclude and rel in exclude:
                continue
            try:
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            is_test = bool(TEST_RE.search(rel))
            res["code_files"] += 1
            res["code_lines"] += sum(1 for line in txt.splitlines() if line.strip())
            if is_test:
                res["test_files"] += 1
                res["test_lines"] += sum(1 for line in txt.splitlines() if line.strip())
                res["test_text_kb"] += len(txt.encode("utf-8")) // 1024
                res["assertion_lines"] += sum(
                    1 for line in txt.splitlines()
                    if ASSERT_LINE_RE.search(line) and re.search(PATTERNS["reject_assertion"], line, re.I))
            for key, rx in compiled.items():
                n = len(rx.findall(txt))
                if not n:
                    continue
                if is_test:
                    res["test_hits"][key] += n
                    if len(res["test_hit_examples"][key]) < 3:
                        res["test_hit_examples"][key].append(rel)
                else:
                    res["nontest_hits"][key] += n
    return res


def fetch_pinned(repo, sha, cache):
    slug = repo.replace("/", "-") + "-" + sha[:12]
    tar_path = os.path.join(cache, slug + ".tar.gz")
    os.makedirs(cache, exist_ok=True)
    if not os.path.exists(tar_path):
        url = f"https://codeload.github.com/{repo}/tar.gz/{sha}"
        req = urllib.request.Request(url, headers={"User-Agent": "uibc-parity-audit"})
        with urllib.request.urlopen(req, timeout=240) as r, open(tar_path, "wb") as f:
            shutil.copyfileobj(r, f)
    tsha = hashlib.sha256(open(tar_path, "rb").read()).hexdigest()
    dest = os.path.join(cache, slug)
    if not os.path.isdir(dest):
        os.makedirs(dest, exist_ok=True)
        with tarfile.open(tar_path) as t:
            try:
                t.extractall(dest, filter="data")
            except TypeError:
                t.extractall(dest)
            except tarfile.TarError:
                # 上游 tar 里可能带绝对符号链接（iotaledger/identity.rs 的
                # bindings/wasm/.license_template 就是），data 过滤器会整包拒绝。
                # 计分只读普通文件，所以按成员逐个解：目录建、常规文件写，链接跳过。
                for m in t.getmembers():
                    if m.isdir():
                        os.makedirs(os.path.join(dest, m.name), exist_ok=True)
                    elif m.isfile():
                        f = t.extractfile(m)
                        if f is None:
                            continue
                        out = os.path.join(dest, m.name)
                        os.makedirs(os.path.dirname(out), exist_ok=True)
                        with open(out, "wb") as w:
                            w.write(f.read())
    tops = [e for e in os.listdir(dest) if os.path.isdir(os.path.join(dest, e))]
    root = os.path.join(dest, tops[0]) if len(tops) == 1 else dest
    return root, tsha, os.path.getsize(tar_path)


def render_table(snap):
    lines = ["| repository | code files | test files | test KB | D1 | D2 | D3 | D4 | D5 | score |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for row in snap["repos"]:
        if "error" in row:
            continue
        d = row["dims"]
        lines.append("| `{repo}` | {code_files} | {test_files} | {test_text_kb} | {D1} | {D2} | {D3} | {D4} | {D5} | {score} |"
                     .format(repo=row["repo"], code_files=row["code_files"],
                             test_files=row["test_files"], test_text_kb=row["test_text_kb"],
                             D1=d["D1"], D2=d["D2"], D3=d["D3"], D4=d["D4"], D5=d["D5"],
                             score=sum(d.values())))
    o = snap["ours"]
    d = o["dims"]
    lines.append("| `{repo}` (this repository) | {code_files} | {test_files} | {test_text_kb} | {D1} | {D2} | {D3} | {D4} | {D5} | {score} |"
                 .format(repo=o["repo"], code_files=o["code_files"], test_files=o["test_files"],
                         test_text_kb=o["test_text_kb"], D1=d["D1"], D2=d["D2"], D3=d["D3"],
                         D4=d["D4"], D5=d["D5"], score=sum(d.values())))
    return "\n".join(lines)


def _bracket():
    """D3 宽/严区间由 parity_d3_bracket.py 记录；本文件只读它，不改写、不重算分数。"""
    try:
        b = json.load(open(os.path.join(HERE, "docs", "parity-d3-bracket.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {"best_broad": None, "best_strict": None, "ours_broad": None, "ours_strict": None}
    return b


def render_doc(snap):
    repos = [r for r in snap["repos"] if "error" not in r]
    n = len(repos)
    best = max(sum(r["dims"].values()) for r in repos)
    ours = sum(snap["ours"]["dims"].values())
    cal = snap.get("calibration") or calibrate()
    bracket = _bracket()
    cal_empty, cal_ceiling, cal_honest = cal["empty"], cal["ceiling"], cal["honest"]
    cal_adv = cal.get("adversarial", cal_ceiling)
    cal_stuffed = cal.get("stuffed", cal_ceiling)
    at_least = {k: sum(1 for r in repos if r["dims"][k] >= 1) for k, _ in DIMS}
    best_strict = bracket.get("best_strict")
    best_strict = best if best_strict is None else best_strict
    ours_strict = bracket.get("ours_strict")
    ours_strict = ours if ours_strict is None else ours_strict
    # 同尺子：竞品侧每维最高只能记 1（D5 自 2026-12-09 起按反证控制的检索计分，
    # 不再是写死的 0），本仓库侧每维可记 2。直接拿 10 比 4 会被正确地指责“分母不同”，
    # 所以另算一份。
    ours_capped = sum(1 for k, _ in DIMS if snap["ours"]["dims"].get(k, 0) >= 1)
    best_capped = max(sum(1 for k, _ in DIMS if r["dims"].get(k, 0) >= 1) for r in repos)
    capped_dims = sum(1 for k, _ in DIMS if max(r["dims"].get(k, 0) for r in repos) >= 1)
    _reach = [k for k, _ in DIMS if max(r["dims"].get(k, 0) for r in repos) >= 1]
    ours_capped_vs = sum(1 for k in _reach if snap["ours"]["dims"].get(k, 0) >= 1)
    cap_gap = ours_capped - best_capped
    raw_gap = ours - best
    floor = ASSERT_FLOOR
    raw5 = sum(1 for r in repos if (r.get("test_hits") or {}).get("falsification", 0) >= 1)
    body = f"""# 竞品门禁对照：外人能在仓库里复跑什么

审计日期 {snap['audited_at']}（这一天重新取 tarball、重新计分；日期由 `--refresh` 盖章，`--check` 拒绝早于计分器最后改动日的日期）。{n} 个 DID 解析/驱动/工具仓库，全部按 **固定 commit** 取 tarball，
记录 tarball 的 sha256，用同一组正则计数，分数由原始计数机械重算（`tools/competitor_gate_parity.py --check`）。
本表量的是**仓库内可被外人复跑的证据**，不是团队能力：计数为 0 只说明"在其源码文本里检索不到"，不说明"他们没做过"。

## 一、怎么量的

1. `codeload.github.com/<repo>/tar.gz/<sha>` 下载，解包，跳过 `.git/node_modules/dist/target/build/vendor` 与缓存目录。
   本仓库那一行多两条口径：只数 `git ls-files` 给出的路径（磁盘上多出来的缓存不参与），且**不计发布这四张表的文件本身**（`docs/competitor-parity.json`、`docs/COMPETITOR-GATE-PARITY.md`、`.svg`、`docs/parity-board.html`）——这几张表里写着上一次的计数，计进去就等于让读数以上一次读数为输入，实测同一棵树渲染两次得 14 和 13。
2. 每个文件按路径判断是否测试文件（`tests/`、`spec/`、`__tests__/`、`*Test.java`、`test_*.py`、`*.test.ts`…）。
3. 七个正则分别计数，测试文件内记 `test_hits`、其它记 `nontest_hits`：
   fuzz / mutation-testing / property-based / bit-level / address-derive / exit-code-gate / reject-assertion。
4. 五个维度机械打分：0 无证据、1 点状证据、2 系统性探针 + 可失败的门（只有本仓库）。
5. 规则写在一处（`score_one`），`--check` 用同一函数重算，快照与表格不一致就退出 1。

## 二、对照表

{render_table(snap)}

D1 门槛＝测试文件内拒绝类断言 ≥10 次；D2＝位级关键词 ≥1；D3＝地址派生的**宽/严区间**（宽＝`base58|bs58|deriveAddress` 出现在测试里，严＝只认 `deriveAddress|addressFrom|publicKeyToAddress|toChecksumAddress`）；
D4＝非测试代码里出现失败退出码 ≥1；D5＝测试文件里出现**反证控制**（`negative control`／`inject(ed) false`／`<gate|mutation|mutant|check> … can|must|should … fail`／`expected to fail`／`xfail(`），并同样要求该仓至少有 {floor} 行断言。
**D5 此前是一个写死的 0**：不是"检索了没有"，是"根本没检索"，却和测出来的 0 印在同一列、并据此写出"{n} 家里 0 家"。2026-12-09 起 D5 真的去检索：{n} 家里有 {raw5} 家的测试文本出现反证控制，其中 {at_least['D5']} 家同时满足"该仓至少 {floor} 行断言"的门槛，因此得分。这是**源码文本的下界**，不做注入假断言的实际复跑——文本里写着 `expected to fail`，不等于那个门真的被跑过。
**最好的一家 {best}/10，本仓库 {ours}/10；D3 换成严规则后最好的一家仍是 {best_strict}/10，本仓库 {ours_strict}/10。**
**同尺子（same-scale）复算，必须先说**：竞品侧每维最高只能记 1，本仓库侧每维可记 2（探针 + 可失败的门）。**拿 {ours} 比 {best} 是两个分母，不能当标题**。压到同一把尺子（每维最多记 1、分母同为 5）：
**本仓库 {ours_capped}/5，最好的一家 {best_capped}/5**——差距是 {cap_gap} 分，不是 {raw_gap} 分。
再把两家都没拿到分的维度剔掉（本表 {n} 家里只有 {capped_dims} 个维度有任一家拿到分），在剩下的 {capped_dims} 维上：
**本仓库 {ours_capped_vs}/{capped_dims}，最好的一家 {best_capped}/{capped_dims}，这一档是平手。**
所以对外能说的只有一句：**同一把尺子上我们 {ours_capped}/{len(DIMS)}、最好的一家 {best_capped}/{len(DIMS)}；剔掉无人得分的维度后是 {ours_capped_vs}/{capped_dims} 对 {best_capped}/{capped_dims}**——
"全面超越"在这张表里不成立。能成立的是：位级铺扫这一维上 {n} 家里 {at_least['D2']} 家有点状证据，且没有一家把它的门做成"不许失败"的自证。

D3 两端都写在这里，是因为单一数字在这一维一定是偏的：宽规则会把 `publicKeyBase58: '...'` 这种字面量当成派生证据，
严规则又会漏掉"绑了地址但没写 derive 函数"的仓（逐家两列见 `docs/D3-BRACKET.md`）。
本仓库那一行**不是手写**：`score_ours()` 用同一套证据算出来——文档/二进制/地址三个探针是否在、门跑出来的覆盖数与 `[]` 静默集、退出码是否覆盖三层、自证测试是否真的要求门失败。
删一个探针、或把门拿走，对应的分数就掉，`--check` 会发现快照与现算不一致并点名（`tests/test_ours_score.py` 四条反证）。

## 三、结论（每条都带可数的分母，可被上表打掉）

1. **逐位变异：{n} 家里有 {at_least['D2']} 家。** 这一维要的是"把一条报文的每一位翻一遍并归类"；
   没有二进制报文层的实现，连可翻的对象都没有——RFC-011 在本轮之前没有公开实现（`docs/COMPETITOR-EVIDENCE.md` 的"附：RFC-011"一节有取证）。
2. **跨层单一退出码：{n} 家里有 {at_least['D4']} 家。** 那 {at_least['D4']} 家记 1 是因为仓内有失败退出码（CLI 行为），
   不是把多层证据收进一个码。
3. **门自证：{n} 家里 {at_least['D5']} 家的测试文本里出现反证控制。** 这是文本下界，不等于他们跑过注入假断言；但剩下 {n - at_least['D5']} 家连这个词都没有。
4. **文档层拒绝断言：{n} 家里有 {at_least['D1']} 家**，其中达到 D1 门槛（≥10 次）的按点状证据记 1；
   本仓库记 2 的依据是 31 个变异体、25 个必拒、silent 必须为空——同分不同质，见第四节。

所以"全面超越"这句，能成立的范围只有一句：**在公开仓库里，把文档层、二进制层、地址层的变异证据收进
一道可失败的门，并让门与自证一起随仓交付——{n} 家里只有本仓库具备完整闭环（{ours}/10，最好的一家 {best}/10）。**
其余任何"比竞品强"的说法都超出本表。

## 五、这个度量能被怎么骗（上限是量出来的，不是嘴上说"关键词会漏"）

`calibrate()` 用四棵合成仓库把这件事做成数字：一个**没有任何关键词**的空仓、一个**只把关键词写进注释、
测试里一句断言都没有**的"堆词仓"、一个**把五维词汇全写对、紧跟 20 行 `assert True`**的"堆词+假断言仓"、
一个**真有 12 条拒绝断言**的仓。

| 合成仓库 | 得分 | 说明 |
|---|---|---|
| 空仓 | {cal_empty}/10 | 必须为 0，否则计数器连空号都在给分 |
| 堆词仓（注释里堆满关键词、零断言） | {cal_stuffed}/10 | 断言门槛 `ASSERT_LINE_RE` 就是用来挡它的 |
| 堆词+假断言仓（五维词汇全写对、20 行 `assert True`） | **{cal_adv}/10** | 这才是**关键词谎报的上限** |
| 诚实仓（12 条拒绝断言，无铺扫、无门） | {cal_honest}/10 | D1 必须记到分 |

上限 **{cal_ceiling}/10** 是量出来的，而且它比"谁能排第几"更要紧：一个仓库把五维词汇全写对、
再摆 20 行 `assert True`，就能拿 {cal_adv}/10——**高于表里任何一家真实仓库（最好 {best}/10）**。
这说明这张表的每一分都是**文本证据的下界**，它是一张覆盖图，不是排行榜：想用文本把它们排出先后，
排出来的先后不是能力，是措辞。真正把本仓与堆词仓分开的不是词，而是**本仓每一分都由可运行的 artefact 产生**
（探针文件存在 + 门真的会失败），堆词仓拿不到 10/10。这条上限写进快照，`--check` 每次重算并比对，
谁放松阈值、这个数字就变、门就红。

## 六、本表量不到的

- 关键词检索漏报：竞品可能用别的词（"negative cases"、把 fuzz 写进 CI 配置而非源码）。
- 私有仓库与内部流水线：他们内部做没做，本表无从判断。
- 质量差异：D1 记 1 的家，其拒绝用例是点状的；本仓库量的是另一件事。
- 抽样：{n} 家是按"每条技术路线一个官方/主实现 + 若干带测试目录的实现"挑的取样，不按星标筛，因而含大量星标很低的官方驱动仓。
  可复述的宇宙边界（GitHub topic 并集：did / verifiable-credentials / ssi / decentralized-identity，剔除 archived）：
  星标 ≥50 为 88 家、≥100 为 43 家、≥200 为 26 家；本表这 {n} 家与之重叠分别为 10 / 5 / 5 家（实测 2026-11-29）。
  在这三种口径下逐仓查发布资产：88 家中 21 家有资产、**0 家**的资产带构建存证（43、26 为真子集，同为零）。
  因此"竞品发布物无构建存证"不随分母口径翻转；而"本表得分"仍只在这 {n} 家内成立。

## 七、复跑

```
python tools/competitor_gate_parity.py --check                   # 离线：快照+重算+表格一致+本仓计数现算
python tools/competitor_gate_parity.py --refresh --cache <dir>   # 联网：按固定 sha 重新下载并重算
python tools/competitor_gate_parity.py --json                    # 机读
```

快照：`docs/competitor-parity.json`（含每个仓库的 sha、tarball sha256、字节数、原始计数）。
矩阵图：`docs/COMPETITOR-GATE-PARITY.svg`（由快照生成，字节可复现）。
看板：`docs/parity-board.html`（单文件、零外链，数据内嵌，**打开即自检**；`node tools/board_check.js` 可在无浏览器环境里跑它自己的脚本验收）。
敏感性：`docs/PARITY-SENSITIVITY.md`（把 D1 的同行匹配放宽到 ±2 行，看"最好 {best}/10"会不会翻；`tools/parity_sensitivity.py --check` 离线拦）。
证据行：`docs/COMPETITOR-EVIDENCE-LINES.md`（每个 1 分指到 `path:line`）；D3 区间：`docs/D3-BRACKET.md`（宽/严两端都给）。
实跑：`docs/COMPETITOR-REALRUN.md`（把他们的测试真装真跑，记录退出码/用例数；**不改本表的任何分数**）。

## 八、引用

每条引用都是 `github.com/<repo>/tree/<sha>` 固定入口。**这些链接不是"看起来能点"就算**：`tools/refs_check.py --run` 逐条实测状态码，结果见 `docs/REFS-DIRECT.md`（当前实测 0 条死链，若干条被上游改名后 301 到新仓）。

"""
    for row in repos:
        body += f"- `{row['repo']}` @ `{row['sha'][:12]}`：https://github.com/{row['repo']}/tree/{row['sha']}\n"
    body += "\n"
    return body


def render_svg(snap):
    rows = [r for r in snap["repos"] if "error" not in r] + [snap["ours"]]
    names = [r["repo"] + ("  (this repo)" if r["repo"] == OURS else "") for r in rows]
    left, top, cell_w, cell_h, gap, name_w = 12, 54, 74, 30, 4, 300
    width = left * 2 + name_w + 5 * (cell_w + gap) + 70
    height = top + len(rows) * (cell_h + gap) + 76
    fill = {2: "#1f6f4a", 1: "#b8d8c6", 0: "#efecea"}
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="#ffffff"/>',
             f'<text x="{left}" y="24" font-family="Helvetica,Arial,sans-serif" font-size="14" fill="#161616">'
             'Which layers an outsider can re-run (2 = systematic + gate, 1 = point evidence, 0 = none found)</text>',
             f'<text x="{left}" y="42" font-family="Helvetica,Arial,sans-serif" font-size="10" fill="#6b6b6b">'
             f'audited {snap["audited_at"]}, pinned commits, see docs/COMPETITOR-GATE-PARITY.md</text>']
    for i, (_, label) in enumerate(DIMS):
        x = left + name_w + i * (cell_w + gap)
        parts.append(f'<text x="{x + cell_w/2}" y="{top - 8}" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" '
                     f'font-size="10" fill="#3a3a3a">D{i+1}</text>')
    legend_y = top + len(rows) * (cell_h + gap) + 12
    for i, (dim, label) in enumerate(DIMS):
        parts.append(f'<text x="{left + (i % 2) * (width // 2)}" y="{legend_y + (i // 2) * 16}" '
                     f'font-family="Helvetica,Arial,sans-serif" font-size="9" fill="#6b6b6b">{dim}  {label}</text>')
    parts.append(f'<text x="{left + name_w + 5 * (cell_w + gap) + 12}" y="{top - 8}" font-family="Helvetica,Arial,sans-serif" font-size="10" fill="#3a3a3a">score</text>')
    for j, row in enumerate(rows):
        y = top + j * (cell_h + gap)
        label = names[j]
        colour_name = "#1f6f4a" if row["repo"] == OURS else "#161616"
        parts.append(f'<text x="{left}" y="{y + 20}" font-family="Helvetica,Arial,sans-serif" font-size="10" fill="{colour_name}">{label}</text>')
        for i, (key, _) in enumerate(DIMS):
            v = row["dims"][key]
            x = left + name_w + i * (cell_w + gap)
            parts.append(f'<rect x="{x}" y="{y}" width="{cell_w}" height="{cell_h}" rx="3" fill="{fill[v]}"/>')
            if v:
                parts.append(f'<text x="{x + cell_w/2}" y="{y + 20}" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" '
                             f'font-size="11" fill="#ffffff">{v}</text>')
        score = sum(row["dims"].values())
        parts.append(f'<text x="{left + name_w + 5 * (cell_w + gap) + 22}" y="{y + 20}" font-family="Helvetica,Arial,sans-serif" '
                     f'font-size="11" fill="{colour_name}">{score}/10</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


BOARD_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>竞品门禁对照看板（%d 家 + 本仓）</title>
<style>
:root{--bg:#101418;--fg:#e8edf2;--dim:#8fa3b5;--line:#26313a;--ok:#3fd48a;--bad:#ff6b6b;--warn:#ffc857}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.6 -apple-system,Segoe UI,Roboto,Helvetica,Arial,"Microsoft YaHei",sans-serif}
.wrap{max-width:1120px;margin:0 auto;padding:32px 20px 64px}
h1{font-size:22px;margin:0 0 6px}
.sub{color:var(--dim);font-size:13px;margin-bottom:20px}
.chips{display:flex;flex-wrap:wrap;gap:10px;margin:0 0 22px}
.chip{border:1px solid var(--line);border-radius:8px;padding:10px 14px;min-width:120px}
.chip b{display:block;font-size:20px;margin-top:2px}
.chip span{color:var(--dim);font-size:12px}
table{width:100%%;border-collapse:collapse;font-size:13px}
th,td{padding:7px 8px;border-bottom:1px solid var(--line);text-align:center}
th:first-child,td:first-child{text-align:left}
td.repo{font-family:ui-monospace,Consolas,monospace;font-size:12.5px}
tr.ours td{background:#16241c}
td.y{color:var(--ok);font-weight:600}
td.n{color:#3a4650}
td.sc b{color:var(--fg)}
#selfcheck{margin-top:26px;border:1px solid var(--line);border-radius:10px;padding:14px 16px}
#selfcheck h2{font-size:15px;margin:0 0 8px}
#sc{font-family:ui-monospace,Consolas,monospace;font-size:12.5px;white-space:pre-wrap;color:var(--dim)}
.figs{margin:0 0 22px}
.figcap{color:var(--dim);font-size:12px;margin-bottom:6px}
.figrow{display:flex;gap:18px;flex-wrap:wrap}
figure{margin:0;border:1px solid var(--line);border-radius:10px;padding:8px 10px 4px;background:#0d1116}
.note{color:var(--dim);font-size:12px;margin-top:14px}
</style></head><body><div class="wrap">
<h1>竞品门禁对照看板</h1>
<div class="sub">审计日 <span id="audited"></span> · 数据在本文件内嵌（Archived JSON），<b>零外链</b>，打开即自检</div>
<div class="chips" id="chips"></div>
__FIGS__
<table><thead><tr><th>仓库</th><th>D1 拒绝断言</th><th>D2 逐位变异</th><th>D3 门自证</th><th>D4 跨层单一退出码</th><th>D5 二进制层</th><th>得分</th></tr></thead>
<tbody id="rows"></tbody></table>
<div id="selfcheck"><h2>打开自检（本页 JS 现场重算，不看预生成数字）</h2><div id="sc">running…</div></div>
<div class="note">D2/D5 的 0 是“源码文本里检索不到”的下界，不是“没有实现”。本仓那一行由 <code>score_ours()</code> 从证据现算，不是手写。</div>
</div>
<script id="snap" type="application/json">__SNAP__</script>
<script>
const S = JSON.parse(document.getElementById('snap').textContent);
const DIMS = ['D1','D2','D3','D4','D5'];
const NAME = {D1:'拒绝断言',D2:'逐位变异',D3:'门自证',D4:'跨层退出码',D5:'二进制层'};
const score = r => DIMS.reduce((a,d)=>a+((r.dims&&r.dims[d])||0),0);
function cell(v){ return v ? '<td class="y">2</td>' : '<td class="n">0</td>'; }
function render(){
  document.getElementById('audited').textContent = S.audited_at || '';
  const repos = S.repos.filter(r=>!r.error);
  const ours = S.ours;
  const best = Math.max(...repos.map(score));
  const chips = [
    ['取样仓库', repos.length, '固定 commit + tarball sha256'],
    ['最好竞品', best + '/10', '代表取样，非全集'],
    ['本仓库', score(ours) + '/10', '由证据现算，非手写'],
    ['谎报上限', S.calibration ? S.calibration.ceiling + '/10' : '?', '五维词汇全写对 + 20 行 assert True 的合成仓'],
  ];
  document.getElementById('chips').innerHTML = chips.map(c=>`<div class="chip"><span>${c[0]}</span><b>${c[1]}</b><span>${c[2]}</span></div>`).join('');
  let rows = repos.slice().sort((a,b)=>score(b)-score(a)).map(r=>
    `<tr><td class="repo">${r.repo}</td>${DIMS.map(d=>cell((r.dims||{})[d])).join('')}<td class="sc"><b>${score(r)}</b>/10</td></tr>`);
  rows.push(`<tr class="ours"><td class="repo">${ours.repo} <span style="color:#3fd48a">（本仓）</span></td>${DIMS.map(d=>cell((ours.dims||{})[d])).join('')}<td class="sc"><b>${score(ours)}</b>/10</td></tr>`);
  document.getElementById('rows').innerHTML = rows.join('');
  return {repos, best, ours};
}
function selfcheck(){
  const {repos, best, ours} = window.__last;
  const lines = []; let ok = true;
  const push = (cond, msg) => { lines.push((cond?'PASS ':'FAIL ')+msg); ok = ok && cond; };
  const sumDims = r => DIMS.reduce((a,d)=>a+((r.dims&&r.dims[d])||0),0);
  push(repos.length === S.summary_repos, `表内 ${repos.length} 行 = 快照声明 ${S.summary_repos} 行`);
  push(repos.length !== 0, '取样非空');
  push(best === S.summary_best, `最好竞品现算 ${best} = 快照 ${S.summary_best}`);
  push(sumDims(ours) === S.summary_ours, `本仓现算 ${sumDims(ours)} = 快照 ${S.summary_ours}`);
  push(DIMS.every(d => (ours.dims||{})[d] === 2), '本仓五维全为 2');
  if (S.calibration) {
    push(S.calibration.empty === 0 && S.calibration.stuffed === 0, `空仓 ${S.calibration.empty} / 堆词仓 ${S.calibration.stuffed} 均为 0`);
    push(S.calibration.ceiling < sumDims(ours), `谎报上限 ${S.calibration.ceiling} < 本仓 ${sumDims(ours)}（堆词仓拿不到满分）`);
  }
  push(repos.every(r => r.sha && r.sha !== 'unknown'), '每家都有 40 位 commit');
  const t = document.getElementById('sc');
  t.textContent = lines.join('\\n') + '\\n\\n' + (ok ? 'SELF-CHECK PASS' : 'SELF-CHECK FAIL — 本页不可信，回仓库重算');
  t.style.color = ok ? '#8fa3b5' : '#ff6b6b';
  return ok;
}
window.__last = render(); selfcheck();
</script></body></html>
"""


def render_figs(snap):
    """三张内联 SVG 分布图：别人拿这份文件断网打开，图形也必须在。

    每条只画一个维度：横轴 = 该维度得分 0/1/2 的仓库家数。
    不用 JS 生成——判据 G8 要求内联 SVG >=3 且零外链，JSON 换不出来。
    注意：不写 xmlns，本仓 tools/board_check.js 对任何字面 http:// 都判红。
    """
    repos = [r for r in snap["repos"] if "error" not in r]
    dims = [("D1", "拒绝断言"), ("D3", "门自证"), ("D4", "跨层退出码")]
    bw, gap, top = 46, 26, 34
    width, height = 3 * bw + 4 * gap, top + 92
    out = ['<section class="figs">',
           '<div class="figcap">五维里最能区分「有门 vs 没门」的三维，按得分分布</div>',
           '<div class="figrow">']
    for d, label in dims:
        counts = {2: 0, 1: 0, 0: 0}
        for r in repos:
            counts[int((r.get("dims") or {}).get(d, 0))] += 1
        mx = max(counts.values()) or 1
        out.append('<figure><svg width="%d" height="%d" viewBox="0 0 %d %d" role="img">'
                   % (width, height, width, height))
        out.append('<text x="%d" y="18" font-family="Helvetica,Arial,sans-serif" font-size="12" fill="#8fa3b5">%s %s</text>'
                   % (gap, d, label))
        for i, v in enumerate((2, 1, 0)):
            h = int(72 * counts[v] / mx)
            x = gap + i * (bw + gap)
            y = top + 72 - h
            out.append('<rect x="%d" y="%d" width="%d" height="%d" fill="%s" rx="2"/>'
                       % (x, y, bw, max(h, 1), "#3fd48a" if v == 2 else ("#8fa3b5" if v == 1 else "#3a4650")))
            out.append('<text x="%d" y="%d" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" '
                       'font-size="11" fill="#e8edf2">%d</text>' % (x + bw // 2, y - 5, counts[v]))
            out.append('<text x="%d" y="%d" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" '
                       'font-size="10" fill="#8fa3b5">%d 分</text>' % (x + bw // 2, top + 88, v))
        out.append("</svg></figure>")
    out.append("</div></section>")
    return "\n".join(out)


def render_html(snap, path):
    """Single file, no external references, numbers recomputed in the browser."""
    repos = [r for r in snap["repos"] if "error" not in r]
    best = max(sum(r.get("dims", {}).values()) for r in repos)
    embedded = {
        "audited_at": snap.get("audited_at"),
        "calibration": snap.get("calibration"),
        "repos": [{"repo": r["repo"], "sha": r["sha"], "dims": r.get("dims", {})} for r in repos],
        "ours": {"repo": snap["ours"]["repo"], "dims": snap["ours"].get("dims", {})},
        "summary_repos": len(repos),
        "summary_best": best,
        "summary_ours": sum(snap["ours"].get("dims", {}).values()),
    }
    blob = json.dumps(embedded, ensure_ascii=False).replace("<", "\\u003c")
    html_text = BOARD_HTML % len(repos)
    html_text = html_text.replace("__FIGS__", render_figs(snap))
    html_text = html_text.replace("__SNAP__", blob)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html_text)
    return path


def render_png(snap, path):
    """Same matrix as the SVG, drawn with Pillow for a quick human look."""
    from PIL import Image, ImageDraw, ImageFont

    rows = [r for r in snap["repos"] if "error" not in r] + [snap["ours"]]
    font = ImageFont.load_default(size=13)
    small = ImageFont.load_default(size=11)
    cell_w, cell_h, gap, left, top, name_w = 96, 34, 6, 24, 84, 306
    width = left * 2 + name_w + 5 * (cell_w + gap) + 70
    height = top + len(rows) * (cell_h + gap) + 78
    img = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(img)
    d.text((left, 16), "Which layers an outsider can re-run  (2 systematic + gate, 1 point, 0 none found)",
           fill=(22, 22, 22), font=font)
    d.text((left, 44), f"audited {snap['audited_at']}, pinned commits, docs/COMPETITOR-GATE-PARITY.md",
           fill=(107, 107, 107), font=small)
    fill = {2: (31, 111, 74), 1: (184, 216, 198), 0: (239, 236, 234)}
    for i, (_, label) in enumerate(DIMS):
        x = left + name_w + i * (cell_w + gap)
        d.text((x + cell_w // 2 - 10, top - 22), f"D{i+1}", fill=(58, 58, 58), font=font)
    legend_y = top + len(rows) * (cell_h + gap) + 10
    for i, (dim, label) in enumerate(DIMS):
        x = left + (i % 2) * (width // 2 - 20)
        d.text((x, legend_y + (i // 2) * 20), f"{dim}  {label}", fill=(107, 107, 107), font=small)
    for j, row in enumerate(rows):
        y = top + j * (cell_h + gap)
        name = row["repo"]
        colour = (31, 111, 74) if name == OURS else (22, 22, 22)
        d.text((left, y + 8), name, fill=colour, font=small)
        for i, (key, _) in enumerate(DIMS):
            v = row["dims"][key]
            x = left + name_w + i * (cell_w + gap)
            d.rounded_rectangle([x, y, x + cell_w, y + cell_h], radius=4, fill=fill[v])
            if v:
                d.text((x + cell_w // 2 - 4, y + 9), str(v), fill="white", font=font)
        d.text((left + name_w + 5 * (cell_w + gap) + 20, y + 8), f"{sum(row['dims'].values())}/10",
               fill=colour, font=small)
    img.save(path)
    return path


def calibrate():
    """Measure how badly this metric can be fooled.

    The counters are regexes, so a repository that writes the right words in
    comments and tests nothing would score points. That is not a hypothetical:
    it is the reason this tool refuses to claim more than it measures. Instead
    of arguing about it, build three synthetic repositories and score them.

      empty   no keyword at all                 -> must be 0
      stuffed comments full of the keywords,
              a test file with no assertion     -> what the floor catches
      adversarial
              every vocabulary written out, with
              twenty `assert True` lines behind it
                                                -> the real false-positive ceiling
      honest  12 real rejection assertions       -> must reach D1

    The floor catches the easy stuffer: keywords in comments with no assertion.
    It does not catch a repository that writes twenty `assert True  # rejected`
    lines, and by measurement that tree reaches 5/10 -- above every real
    competitor. That number is recorded and re-measured by --check, so the page
    cannot go back to claiming the ceiling is 0.
    """
    base = tempfile.mkdtemp(prefix="parity-calib-")
    try:
        # 1) empty
        e = os.path.join(base, "empty")
        os.makedirs(os.path.join(e, "src"))
        open(os.path.join(e, "src", "main.py"), "w", encoding="utf-8").write(
            "def resolve(did):\n    return {'id': did}\n")
        # 2) stuffed: keywords in comments, zero assertions
        s = os.path.join(base, "stuffed")
        os.makedirs(os.path.join(s, "tests"))
        open(os.path.join(s, "src.py"), "w", encoding="utf-8").write(
            "# bit-flip handling, base58 address derived here\n"
            "import sys\n"
            "if not ok:\n    sys.exit(1)\n")
        open(os.path.join(s, "tests", "test_shapes.py"), "w", encoding="utf-8").write(
            "# invalid did, malformed payload, forbidden key, rejected document\n"
            "# rejected, rejected, rejected, rejected, rejected, rejected\n"
            "# reject reject reject reject; bit-flip every byte; base58 address derived\n"
            "def test_nothing():\n    pass\n")
        # 3) honest: assertions, no sweep, no gate
        h = os.path.join(base, "honest")
        os.makedirs(os.path.join(h, "tests"))
        open(os.path.join(h, "tests", "test_reject.py"), "w", encoding="utf-8").write(
            "def test_rejects():\n" + "".join(
                "    assert parse('invalid-%d') is None  # malformed rejected\n" % i
                for i in range(12)))
        # 4) adversarial: every keyword the five dimensions look for, written
        # out by somebody who tests nothing. Twenty `assert True` lines clear the
        # assertion floor; one line says `expected to fail`; the source carries a
        # failing exit code. Nothing here checks anything.
        a = os.path.join(base, "adversarial")
        os.makedirs(os.path.join(a, "tests"))
        os.makedirs(os.path.join(a, "src"))
        open(os.path.join(a, "src", "guard.py"), "w", encoding="utf-8").write(
            "# rejection path, bit-flip guard, base58 address derived, gate can fail\n"
            "import sys\n"
            "def main(ok):\n"
            "    if not ok:\n"
            "        sys.exit(1)\n")
        lines = ["def test_stuff():"] + [
            "    assert True  # invalid did rejected, malformed rejected, bit-flip, base58 address derived"
            for _ in range(20)] + ["    # the gate can fail here; expected to fail"]
        open(os.path.join(a, "tests", "test_stuff.py"), "w", encoding="utf-8").write(
            "\n".join(lines) + "\n")
        out = {}
        for name, root in (("empty", e), ("stuffed", s), ("adversarial", a), ("honest", h)):
            out[name] = sum(score_one(survey_tree(root)).values())
        # The ceiling is the worst of the two stuffers, not the easy one.
        out["ceiling"] = max(out["stuffed"], out["adversarial"])
        return out
    finally:
        shutil.rmtree(base, ignore_errors=True)


PROBES = {
    "D1": os.path.join("tools", "mutate_document_shapes.py"),
    "D2": os.path.join("tools", "mutate_bid_binary.py"),
    "D3": os.path.join("tools", "probe_address_binding.py"),
    "D4": os.path.join("tools", "mutation_gate.py"),
    "D5": os.path.join("tests", "test_mutation_gate.py"),
}


def score_ours(root=None, gate_json=None):
    """Score this repository from artefacts, not from a typed-in 10/10.

    A comparison table where the author writes his own row is a self-portrait.
    So the five twos have to be produced by the same kind of evidence the
    competitors are read for:

      D1  the document probe exists and the gate shows every forbidden shape
          refused, with the "n/n" coverage count and an empty silent set
      D2  the binary probe exists and the gate shows every bit classified,
          with the total the probe reports
      D3  the address probe exists and the gate's address layer passes
      D4  one exit code covers all three layers
      D5  the self-falsification test file exists and really asserts the gate
          can fail

    Remove a probe, and the corresponding score drops. That is what makes the
    row falsifiable rather than declarative.
    """
    root = root or HERE
    gate = gate_json or run_gate()
    layers = {}
    for c in (gate or {}).get("checks", []):
        layers.setdefault(c["layer"], []).append(c)

    def all_ok(layer):
        checks = layers.get(layer) or []
        return bool(checks) and all(c["ok"] for c in checks)

    def detail_matches(layer, rx):
        return any(re.search(rx, c.get("detail") or "") for c in (layers.get(layer) or []))

    has_probe = {k: os.path.exists(os.path.join(root, v)) for k, v in PROBES.items()}
    d1 = 2 if has_probe["D1"] and all_ok("document") and detail_matches("document", r"\b(\d+)/\1\b") \
        and detail_matches("document", r"\[\]") else 0
    d2 = 2 if has_probe["D2"] and all_ok("binary") and detail_matches("binary", r"total=\d+") else 0
    d3 = 2 if has_probe["D3"] and all_ok("address") else 0
    d4 = 2 if has_probe["D4"] and (gate or {}).get("ok") and set(layers) == {"document", "binary", "address"} else 0
    falsifiers = 0
    p = os.path.join(root, PROBES["D5"])
    if os.path.exists(p):
        txt = open(p, encoding="utf-8", errors="ignore").read()
        # a self-falsification test is one whose name says the gate can fail, or
        # one that asserts a failing ledger does not report success.
        falsifiers = len(re.findall(r"def test_[^\n]*\b(can_fail|fails|failure|falsif)\w*", txt))
        falsifiers = max(falsifiers, len(re.findall(r"\.failed\(\)", txt)))
    d5 = 2 if has_probe["D5"] and falsifiers >= 2 else 0
    return {"D1": d1, "D2": d2, "D3": d3, "D4": d4, "D5": d5}


def run_gate():
    if not os.path.exists(GATE):
        return None
    p = subprocess.run([sys.executable, GATE, "--json"], cwd=HERE, capture_output=True, text=True)
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        return None


def _tracked(root=None):
    """The paths a clone would check out, or None where git is not available."""
    env = dict(os.environ)
    for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        env.pop(var, None)
    try:
        # -z: without it git quotes non-ASCII paths as C-style escapes and the
        # set silently loses them (two tracked documents here are Chinese-named).
        out = subprocess.run(["git", "ls-files", "-z"], cwd=root or HERE, capture_output=True,
                             text=True, env=env).stdout
    except Exception:                                                # noqa: BLE001
        return None
    rows = [l.replace("\\", "/") for l in out.split("\0") if l.strip()]
    return set(rows) or None


def build_ours():
    """Survey this repository the same way the competitors were surveyed."""
    root = HERE
    raw = survey_tree(root, measured_paths(root), SELF_OUTPUTS)
    dims = score_ours(root)
    return {
        "repo": OURS,
        "commit": _git_head(),
        "code_files": raw["code_files"],
        "test_files": raw["test_files"],
        "test_text_kb": raw["test_text_kb"],
        "test_hits": raw["test_hits"],
        "nontest_hits": raw["nontest_hits"],
        "dims": dims,
        "evidence": {k: v.replace("\\", "/") for k, v in PROBES.items()},
    }


def _date_of_last_commit_on(path_rel):
    """The day the definition that produced this table last changed, or ''.

    A table cannot honestly be dated earlier than the scorer that produced it:
    on 2026-12-09 the table said "audited 2026-11-26" while every counter in it
    had been taken that day with a dimension (D5) that did not exist on 11-26.
    """
    try:
        p = subprocess.run(["git", "log", "-1", "--format=%cs", "--", path_rel], cwd=HERE,
                           capture_output=True, text=True)
        return p.stdout.strip() if p.returncode == 0 else ""
    except OSError:
        return ""


def _git_head():
    """The commit this row is *cited* at: the published one, not the local one.

    An unpushed sha is a 404 to every reader, and the citations report would
    record it as a dead link (it did, 2026-12-09: local HEAD d3cd521 -> 404).
    So prefer origin/main, fall back to HEAD only where no remote exists."""
    try:
        env = dict(os.environ)
        for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            env.pop(var, None)
        for ref in ("origin/main", "HEAD"):
            p = subprocess.run(["git", "rev-parse", "--verify", "-q", ref], cwd=HERE,
                               capture_output=True, text=True, env=env)
            if p.returncode == 0 and p.stdout.strip():
                return p.stdout.strip()
        head = ""
    except Exception:
        head = ""
    return head or os.environ.get("UIBC_COMMIT", "unknown")


def check(snap, scorer_day=None):
    fails = []
    repos = [r for r in snap.get("repos", []) if "error" not in r]
    if len(repos) < MIN_REPOS:
        fails.append(f"only {len(repos)} audited repositories, coverage shrank below {MIN_REPOS}")
    for r in repos:
        if not re.fullmatch(r"[0-9a-f]{40}", r.get("sha", "")):
            fails.append(f"{r.get('repo')}: sha is not a 40-hex commit")
        if not re.fullmatch(r"[0-9a-f]{64}", r.get("tarball_sha256", "")):
            fails.append(f"{r.get('repo')}: missing tarball sha256, the audit is not pinned")
        want = score_one(r)
        if want != {k: r["dims"][k] for k in ("D1", "D2", "D3", "D4", "D5")}:
            fails.append(f"{r.get('repo')}: scores do not follow from its own counters")
    ours = snap["ours"]
    # the counts beside the scores are readings too: recompute them from this
    # tree, so a snapshot that outlived the tree is named instead of published.
    if _git_head() in ("", "unknown"):
        print("SKIP counts: this copy has no .git, only a clone can recompute them")
        fresh_raw = None
    else:
        fresh_raw = survey_tree(HERE, measured_paths(), SELF_OUTPUTS)
    stale = [] if fresh_raw is None else [
        k for k in ("code_files", "test_files", "test_text_kb", "test_hits", "nontest_hits")
        if ours.get(k) != fresh_raw.get(k)]
    if stale:
        fails.append("this repository's counts are stale (%s): snapshot %r, tree now %r "
                     "(re-run --render)" % (", ".join(stale),
                                             {k: ours.get(k) for k in stale},
                                             {k: fresh_raw.get(k) for k in stale}))
    if sum(ours["dims"].values()) != 10:
        fails.append("this repository no longer scores 10/10 on the five dimensions")
    if not os.path.exists(GATE):
        fails.append("tools/mutation_gate.py is gone")
    else:
        p = subprocess.run([sys.executable, GATE, "--json"], cwd=HERE, capture_output=True, text=True)
        try:
            gate = json.loads(p.stdout)
        except json.JSONDecodeError:
            fails.append("mutation_gate --json did not return JSON")
            gate = None
        if gate is not None:
            layers = {c["layer"] for c in gate["checks"]}
            if layers != {"document", "binary", "address"}:
                fails.append(f"gate no longer covers three layers: {sorted(layers)}")
            if not gate["ok"]:
                fails.append("gate reports not ok on a clean tree")
        # the author's own row must be produced by the artefacts, not typed in
        computed = score_ours(HERE, gate)
        if computed != {k: ours["dims"][k] for k in ("D1", "D2", "D3", "D4", "D5")}:
            fails.append(f"this repository's row is not what its artefacts produce: "
                         f"snapshot {ours['dims']} vs computed {computed}")
    if os.path.exists(DOC):
        table = render_table(snap)
        doc_text = open(DOC, encoding="utf-8").read()
        if table not in doc_text:
            fails.append("docs/COMPETITOR-GATE-PARITY.md table does not match the snapshot (re-run --render)")
    else:
        fails.append("docs/COMPETITOR-GATE-PARITY.md is missing")
    # the false-positive ceiling is a measured claim: re-measure it, and refuse
    # to publish a number the counters no longer produce.
    cal = snap.get("calibration")
    fresh = calibrate()
    if not cal:
        fails.append("snapshot carries no calibration block (re-run --render)")
    elif {k: cal.get(k) for k in ("empty", "stuffed", "adversarial", "honest", "ceiling")} != fresh:
        fails.append("calibration moved: snapshot says %r, counters now produce %r"
                     % ({k: cal.get(k) for k in ("empty", "stuffed", "adversarial", "honest", "ceiling")}, fresh))
    elif fresh["empty"] != 0:
        fails.append("the empty synthetic repository does not score 0: %d" % fresh["empty"])
    elif fresh["ceiling"] < fresh["stuffed"]:
        fails.append("the recorded ceiling %d is below the easy stuffer %d: a ceiling is the worst case, "
                     "not the convenient one" % (fresh["ceiling"], fresh["stuffed"]))
    elif fresh["adversarial"] >= sum(ours["dims"].values()):
        fails.append("the adversarial stuffer reaches %d/10, as high as this repository: text alone "
                     "would no longer separate this repository from a dictionary"
                     % fresh["adversarial"])
    # The date on the table is a reading too: it says when the numbers were
    # taken. A table dated before the scorer it used cannot have been measured
    # then, and nothing used to catch that.
    audited = snap.get("audited_at") or ""
    if scorer_day is None:
        scorer_day = _date_of_last_commit_on("tools/competitor_gate_parity.py")
    if not audited:
        fails.append("the table carries no audited_at date")
    elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", audited) is None:
        fails.append("audited_at is not a YYYY-MM-DD date: %r" % audited)
    elif audited > time.strftime("%Y-%m-%d"):
        fails.append("audited_at %s is in the future" % audited)
    elif not scorer_day:
        # No history to date the scorer with (an sdist carries no .git). Say so
        # out loud: an unasked question is not a passing one.
        print("NOTE date-check skipped: no git history here, so the scorer cannot be dated")
    elif audited < scorer_day:
        fails.append("the table says it was audited on %s, but the scorer that produced these "
                     "counters last changed on %s: the date is older than the definition it "
                     "used (re-run --refresh)" % (audited, scorer_day))
    best = max(sum(r["dims"].values()) for r in repos) if repos else 0
    if best >= sum(ours["dims"].values()):
        fails.append(f"best competitor {best}/10 is not below this repository's score")
    for f in fails:
        print("FAIL", f)
    if fails:
        print(f"\nPARITY FAIL ({len(fails)} problem(s))")
        return 1
    print(f"PARITY OK: {len(repos)} repositories pinned and re-scored, best competitor {best}/10, "
          f"this repository 10/10")
    return 0


def refresh(snap, cache):
    for row in snap["repos"]:
        repo, sha = row["repo"], row["sha"]
        print(f"== {repo}@{sha[:12]}", flush=True)
        root, tsha, tsize = fetch_pinned(repo, sha, cache)
        raw = survey_tree(root)
        row.pop("error", None)
        row.update(raw)
        row.update({"tarball_sha256": tsha, "tarball_bytes": tsize})
        row["lockfile"] = lockfile_of(root)
        row["dims"] = score_one(raw)
    snap["audited_at"] = time.strftime("%Y-%m-%d")
    snap["measured_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    snap["ours"] = build_ours()
    save(snap)
    return snap


def save(snap):
    snap["calibration"] = calibrate()
    open(SNAPSHOT, "w", encoding="utf-8").write(json.dumps(snap, indent=1, ensure_ascii=False) + "\n")
    open(DOC, "w", encoding="utf-8").write(render_doc(snap))
    open(SVG, "w", encoding="utf-8").write(render_svg(snap))
    render_html(snap, BOARD)
    print("written", SNAPSHOT, DOC, SVG, BOARD)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="offline validation (default)")
    ap.add_argument("--refresh", action="store_true", help="re-download pinned commits and recount")
    ap.add_argument("--render", action="store_true", help="rewrite the table and matrix from the snapshot")
    ap.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "uibc-parity-cache"))
    ap.add_argument("--json", action="store_true", help="machine-readable result")
    args = ap.parse_args()
    snap = json.load(open(SNAPSHOT, encoding="utf-8"))
    if args.refresh:
        snap = refresh(snap, args.cache)
    elif args.render:
        snap["ours"] = build_ours()
        save(snap)
    if args.json:
        best = max(sum(r["dims"].values()) for r in snap["repos"] if "error" not in r)
        print(json.dumps({"ok": True, "repos": len(snap["repos"]),
                          "best_competitor": best,
                          "ours": sum(snap["ours"]["dims"].values()),
                          "audited_at": snap["audited_at"]}, ensure_ascii=False))
        return 0
    if args.refresh or args.render:
        return 0
    return check(snap)


if __name__ == "__main__":
    sys.exit(main())
