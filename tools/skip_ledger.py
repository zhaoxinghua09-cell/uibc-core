"""Every way this suite decides not to run something, in one table.

The defect: a skipped guard and a passing guard print the same word, `ok`. The suite
reports `63 skipped` next to `4142 passed`, and the reader has no way to tell whether
the skips are "this archive has no .github/" (honest) or "this check kept failing so
somebody marked it skip" (a hole). Round 37 added thirteen skips in one commit; that
is the kind of change that should show up somewhere a person reads.

This tool enumerates the skip sites statically, from the AST, so it needs no run and
works in an unpacked sdist too. Each site records:

  * file and line
  * scope: module (decides the whole file), test (one test), marker (a condition)
  * the reason string, verbatim, or `None` when the code passed no reason
  * the condition, as source text, for `skipif`

Then `--check` holds the page to the tool, and the page to three rules:

  * no site may have an empty reason, and no reason may be shorter than 25 characters -
    "no CI" is not a reason, it is a shrug;
  * every file with a skip must appear on the page;
  * the totals on the page must be the totals the tool counts.

What this does not do: decide whether a reason is honest. That is a judgement, and this
project does not put judgements behind a gate. It only refuses silence.
"""
import argparse
import ast
import os
import re
import sys

ROOT = os.environ.get("SKIP_LEDGER_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "tests")
PAGE = os.path.join(ROOT, "docs", "SKIP-LEDGER.md")
MIN_REASON = 25

ROW = re.compile(r"^\|\s*`(?P<file>[^`]+)`\s*\|\s*(?P<line>\d+)\s*\|\s*(?P<scope>[a-z]+)\s*\|\s*"
                 r"(?P<reason>.*?)\s*\|$")


def _module_strings(tree):
    """`SKIP_WHY = "third-party Go check unavailable: ..."` is a reason, so read it.

    Half the suite states its reason through a module-level constant. A tool that
    insisted on a literal in the decorator would report those as silence - which is
    the same defect that made the first version call 45 formatted reasons absent.
    """
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            t = node.targets[0]
            if isinstance(t, ast.Name) and isinstance(node.value, ast.Constant) \
                    and isinstance(node.value.value, str):
                out[t.id] = node.value.value
    return out


def _resolve(node, consts):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value, False
    if isinstance(node, ast.Name) and node.id in consts:
        return consts[node.id], False
    try:
        return ast.unparse(node), True
    except Exception:                                      # noqa: BLE001
        return "<unparseable reason>", True


def _reason(call, positional=False, consts=None, name=""):
    """The reason as it is written, wherever the idiom puts it.

    `pytest.skip(msg)` carries it first; `unittest.skipIf(cond, msg)` carries it second;
    `pytest.mark.skipif(cond, reason=msg)` carries it by keyword. All three are reasons;
    a reader that only accepts one of them reports the other two as silence.
    """
    consts = consts or {}
    # The keyword wins: `skipif(cond, reason="...")` puts the condition first, and a
    # reader that takes the first positional argument reports the condition as the
    # reason - `not CI.is_file()` is a condition, not an explanation.
    for kw in call.keywords:
        if kw.arg == "reason" and isinstance(kw.value, (ast.Constant, ast.Name)):
            text, dyn = _resolve(kw.value, consts)
            if not dyn or len(text) > 10:
                return text, dyn
    cands = []
    # `skip`/`skipIf` split the arguments differently: skip(msg), skipIf(cond, msg).
    takes_condition = name.endswith("skipIf") or name.endswith("skipUnless")
    if takes_condition and len(call.args) > 1:
        cands.append(call.args[1])
    elif call.args:
        # skip(msg) and pytest.skip(msg): the message is the first argument, and a
        # decorator that passed it positionally must not be read as silence.
        cands.append(call.args[0])
    elif not positional and len(call.args) > 1:
        cands.append(call.args[1])
    for v in cands:
        text, dyn = _resolve(v, consts)
        return text, dyn
    return None, False


def _cond(call):
    if not call.args:
        return ""
    try:
        return ast.unparse(call.args[0])
    except Exception:                                      # noqa: BLE001
        return "<unparseable>"


def _call_name(node):
    f = node.func
    parts = []
    while isinstance(f, ast.Attribute):
        parts.append(f.attr)
        f = f.value
    if isinstance(f, ast.Name):
        parts.append(f.id)
    return ".".join(reversed(parts))


def _guard(lines, lineno, col):
    """The `if` a module-level skip sits under, as source text.

    A module-level `pytest.skip(...)` is the *body* of a guard, not the guard itself:
    the skip call's first argument is the reason, and the condition lives one level out.
    Reading the source upward is the only way to recover it without parent links.
    """
    for i in range(lineno - 2, -1, -1):
        text = lines[i]
        if not text.strip() or text.lstrip().startswith("#"):
            continue
        indent = len(text) - len(text.lstrip())
        if indent < col:
            stripped = text.strip()
            if stripped.startswith(("if ", "elif ")) and stripped.endswith(":"):
                return stripped[:-1]
            return ""
    return ""


def tests_in(path):
    """How many `def test_` this file declares - a static count, not a collection."""
    n = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.lstrip().startswith("def test_"):
                n += 1
    return n


MECHANISMS = {
    "path": "material that a checkout has and an archive does not (.github/, tools/, interop/, fixtures/)",
    "environment": "a directory or file named by an environment variable, unset on this machine",
    "interpreter": "a program that has to be on PATH (node)",
    "other": "a guard this reader cannot classify from the condition text",
}


def _bound(path):
    """env_bound_names, tolerant of a file that is not there (a fake row in a test)."""
    return env_bound_names(path) if os.path.exists(path) else set()


def mechanism(cond, bound=()):
    """Which kind of missing thing a whole-file guard is about.

    This is a reading of the condition, not a run: `isfile`/`isdir`/`exists` mean the
    file is not there, `which(` means the interpreter is not on PATH, `environ` means a
    variable is unset, and anything else is `other`. Mixed conditions take the most
    specific reading, in that order - so `not CORPUS or not os.path.isfile(...)`
    counts as `path`, because the skip is about material, not about the variable name.
    """
    c = cond or ""
    names = re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", c)
    if "environ" in c or any(n in set(bound) for n in names):
        return "environment"
    if re.search(r"(isfile|isdir|exists)\(", c):
        return "path"
    if re.search(r"\bwhich\(", c):
        return "interpreter"
    if "environ" in c:
        return "environment"
    return "other"


ENV_NAME = re.compile(r"UIBC_[A-Z0-9_]*CORPUS[a-z_]*")


def corpus_variables(path):
    """Every UIBC_*_CORPUS name a test file mentions, read from its source."""
    with open(path, encoding="utf-8") as f:
        return sorted(set(ENV_NAME.findall(f.read())))


BINDING = re.compile(r"(?m)^\s*([A-Z][A-Z0-9_]*)\s*=\s*os\.environ\.get\(\s*[\"'](UIBC_[A-Z0-9_]+)[\"']")


def env_bound_names(path):
    """Module-level names in this file that come from an environment variable.

    `CORPUS = os.environ.get("UIBC_...")` makes `CORPUS` an environment name in this
    file; `CORPUS = vv.CORPUS` does not - the second is a path into the repository.
    Without this distinction `not os.path.isdir(CORPUS)` looks like the same guard in
    both files, which is how the first version of the classifier filed the vendored
    corpus under "environment".
    """
    with open(path, encoding="utf-8") as f:
        return set(m.group(1) for m in BINDING.finditer(f.read()))


def sites_in(path):
    rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    tree = ast.parse(text)
    lines = text.splitlines()
    consts = _module_strings(tree)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = _call_name(node)
            if name == "pytest.skip":
                scope = "module" if node.col_offset == 0 else "test"
                reason, dyn = _reason(node, positional=True, consts=consts)
                out.append({"file": rel, "line": node.lineno, "scope": scope,
                            "reason": reason, "dynamic": dyn,
                            "cond": _guard(lines, node.lineno, node.col_offset) if scope == "module" else ""})
            elif name in ("pytest.mark.skipif", "pytest.mark.skip",
                          "unittest.skipIf", "unittest.skipUnless", "unittest.skip"):
                reason, dyn = _reason(node, consts=consts, name=name)
                out.append({"file": rel, "line": node.lineno, "scope": "marker",
                            "reason": reason, "dynamic": dyn, "cond": _cond(node)})
        elif isinstance(node, ast.Assign):
            v = node.value
            if isinstance(v, ast.Call) and _call_name(v) in (
                    "pytest.mark.skipif", "pytest.mark.skip",
                    "unittest.skipIf", "unittest.skipUnless", "unittest.skip"):
                reason, dyn = _reason(v, consts=consts, name=_call_name(v))
                out.append({"file": rel, "line": node.lineno, "scope": "module",
                            "reason": reason, "dynamic": dyn, "cond": _cond(v)})
    return out


def census():
    rows = []
    for dirpath, _dirs, files in os.walk(TESTS):
        for name in sorted(files):
            if name.endswith(".py"):
                rows.extend(sites_in(os.path.join(dirpath, name)))
    rows.sort(key=lambda r: (r["file"], r["line"]))
    return rows


def reading():
    rows = census()
    by_file = {}
    for r in rows:
        by_file.setdefault(r["file"], []).append(r)
    return {"sites": len(rows), "files": len(by_file),
            "module_scoped": sum(1 for r in rows if r["scope"] == "module"),
            "marker": sum(1 for r in rows if r["scope"] == "marker"),
            "test_scoped": sum(1 for r in rows if r["scope"] == "test"),
            "rows": rows, "by_file": by_file}


def render(r):
    head = [
        "# 跳过账：每一个「不跑」的决定，和它说的理由",
        "",
        "生成：`python tools/skip_ledger.py --write`。核验：`--check`（`make check` 里跑）。",
        "",
        "一个被跳过的检查和一个通过的检查，在终端里看起来是一回事——都算「没红」。"
        "这份账把每一次「决定不跑」摊开：在哪个文件、第几行、决定的是一整个文件还是一个用例、"
        "当时写的理由是哪句话。",
        "",
        "**它不判理由对不对。**「sdist 不带 `.github/`」和「这个检查老红先跳过」在这张表里长得一样；"
        "区别只能由读的人判断。它只拒绝沉默：没有理由、或理由短于 %d 个字符的跳过，`--check` 直接红。" % MIN_REASON,
        "",
        "## 总量",
        "",
        "- 跳过点 **%d** 个，分布在 **%d** 个文件里。" % (r["sites"], r["files"]),
        "- 其中整文件级 **%d** 个（一个条件让整个模块不跑），装饰器级 **%d** 个，用例级 **%d** 个。"
        % (r["module_scoped"], r["marker"], r["test_scoped"]),
        "",
        "## 整文件级：一个条件挡住了什么",
        "",
        "装饰器和用例级的跳过让一条测试不跑；整文件级的让**一个文件里所有用例都不跑**。"
        "文件还在、import 还成功、套件还是绿的，所以单独列出来：条件是哪一句、"
        "本文件写了多少条用例（静态数 `def test_`，不是收集数，也不含夹具驱动的参数化）。",
        "",
        "| 文件 | 守卫条件（源码原文） | 本文件用例 | 理由 |",
        "| --- | --- | ---: | --- |",
    ]
    mod_rows = [x for x in r["rows"] if x["scope"] == "module"]
    mod_body = ["| `%s` | %s | %d | %s |" % (
                    x["file"],
                    ("`%s`" % x["cond"]) if x["cond"] else "（未能从源码取到守卫）",
                    tests_in(os.path.join(ROOT, x["file"])),
                    (x["reason"] or "（没有写理由）").replace("|", "\\|"))
                for x in mod_rows]
    head += mod_body + [
        "",
        "## 整文件级按机制分：挡的是「材料」还是「环境」",
        "",
        "同一句「条件不满足」，背后的东西不一样：有的是**仓库里有、压缩包里没有**"
        "（`.github/`、`tools/`、`interop/`），装 sdist 的人本来就看不到；"
        "有的是**机器上没设那个变量**，在 CI 里也不一定设。三档数字如下，"
        "文件清单跟着列，方便判断「这一档该不该在 CI 里补」。",
        "",
        "| 机制 | 文件 | 用例（静态数） | 意思 | 文件清单 |",
        "| --- | ---: | ---: | --- | --- |",
    ]
    mod_rows = [x for x in r["rows"] if x["scope"] == "module"]
    by_mech = {}
    for x in mod_rows:
        by_mech.setdefault(mechanism(x.get("cond", ""),
                                     env_bound_names(os.path.join(ROOT, x["file"]))), []).append(x)
    mech_body = []
    for name in ("path", "environment", "interpreter", "other"):
        xs = by_mech.get(name)
        if not xs:
            continue
        mech_body.append("| `%s` | %d | %d | %s | %s |" % (
            name, len(xs),
            sum(tests_in(os.path.join(ROOT, x["file"])) for x in xs),
            MECHANISMS[name],
            "、".join("`%s`" % os.path.basename(x["file"]) for x in xs)))
    head += mech_body + [
        "",
        "## 环境变量那一档：8 个语料，仓库里没有，CI 里也没设",
        "",
        "这 8 个文件读的是**别人的语料**（逐条向量），故意不 vendor 进本仓——把别人的树抄进来，"
        "证据就变成我们的了。所以它们在 checkout 里、在 CI 里、在 sdist 里都不会跑，"
        "只有有人把目录挂上、并把变量指过去时才跑。这一节把变量名逐个写出来，"
        "`--check` 要求页面上的名字与源码里出现的名字完全一致：多一个、少一个都红。",
        "",
        "**这一节回答的是「为什么不补」，不是「已经补了」。**",
        "",
        "| 变量 | 文件 | 挂上之后会跑几条用例 |",
        "| --- | --- | ---: |",
    ]
    env_body = []
    env_rows = []
    for x in mod_rows:
        if mechanism(x.get("cond", ""), env_bound_names(os.path.join(ROOT, x["file"]))) != "environment":
            continue
        names = corpus_variables(os.path.join(ROOT, x["file"]))
        for name in names:
            env_rows.append(name)
            env_body.append("| `%s` | `%s` | %d |" % (
                name, os.path.basename(x["file"]),
                tests_in(os.path.join(ROOT, x["file"]))))
        if not names:
            env_rows.append("")
            env_body.append("| （条件里没有点名变量） | `%s` | %d |" % (
                os.path.basename(x["file"]), tests_in(os.path.join(ROOT, x["file"]))))
    head += env_body + [
        "",
        "## 逐条（含整文件级重复列一次，因为那一行也决定了一条装饰器）",
        "",
        "| 文件 | 行 | 范围 | 理由（原文） |",
        "| --- | ---: | --- | --- |",
    ]
    body = []
    for r0 in r["rows"]:
        reason = "（没有写理由）" if not r0["reason"] else r0["reason"].replace("|", "\\|")
        body.append("| `%s` | %d | %s | %s |" % (r0["file"], r0["line"], r0["scope"], reason))
    tail = [
        "",
        "## 怎么读这张表",
        "",
        "- `module` 的意思是：条件不满足时，这个文件里一条测试都不会跑。它们最容易变成"
        "「整个文件从此没人验」，因为文件仍然存在、import 仍然成功、套件仍然绿。",
        "- 同一句理由在多处出现是正常的（例如每个仓外工具都写同一句 `sdist does not ship ...`）。"
        "重复不扣分；**没有理由**才扣。",
        "- 这张表由 AST 数出来，不做运行。因此它数的是「代码里有多少个决定」，"
        "不是「这次跑了几个跳过」；后者由 `pytest -rs` 在跑的时候报。",
        "",
        "## 与它配套的东西",
        "",
        "- `tools/rebuild.py` 的 `WRITERS`：生成件清单，用来判合并冲突该不该由人手工解。",
        "- `docs/CONTROLS.md`：控制页，说明这些门各自防的是什么。",
        "",
    ]
    return "\n".join(head + body + tail)


def problems(rows, page_text=None, counts=None):
    """The rule, as a function of rows, so a test can hand it a fake ledger."""
    bad = []
    for row in rows:
        reason = (row["reason"] or "").strip()
        if not reason:
            bad.append("%s:%d has no reason" % (row["file"], row["line"]))
        elif len(reason) < MIN_REASON:
            bad.append("%s:%d reason is %d chars, under %d: %r"
                       % (row["file"], row["line"], len(reason), MIN_REASON, reason))
    if page_text is None:
        if not os.path.exists(PAGE):
            return ["page missing; run --write"]
        page_text = open(PAGE, encoding="utf-8").read()
    text = page_text
    named = set()
    for line in text.splitlines():
        m = ROW.match(line.strip())
        if m:
            named.add(m.group("file"))
    by_file = {}
    for row in rows:
        by_file.setdefault(row["file"], []).append(row)
    missing = sorted(set(by_file) - named)
    if missing:
        bad.append("these files skip something and are not on the page: %r" % missing)
    mod_rows = [row for row in rows if row["scope"] == "module"]
    want = {}
    for row in mod_rows:
        want.setdefault(mechanism(row.get("cond", ""),
                                  _bound(os.path.join(ROOT, row["file"]))), []).append(row)
    for name, xs in want.items():
        m_mech = re.search(r"^\| `%s` \| (\d+) \| (\d+) \|" % name, text, re.M)
        if not m_mech:
            bad.append("the mechanism row for %r is gone from the page" % name)
            continue
        got_files, got_tests = int(m_mech.group(1)), int(m_mech.group(2))
        exp_tests = sum(tests_in(os.path.join(ROOT, row["file"]))
                        for row in xs if os.path.exists(os.path.join(ROOT, row["file"])))
        if (got_files, got_tests) != (len(xs), exp_tests):
            bad.append("page says %s has %d files / %d tests; the tool counts %d / %d"
                       % (name, got_files, got_tests, len(xs), exp_tests))
    for row in mod_rows:
        path = os.path.join(ROOT, row["file"])
        if not os.path.exists(path):
            continue
        if mechanism(row.get("cond", ""), env_bound_names(path)) != "environment":
            continue
        for name in corpus_variables(os.path.join(ROOT, row["file"])):
            if "| `%s` |" % name not in text:
                bad.append("the environment variable %s is not named on the page" % name)
    m_sites = re.search(r"跳过点 \*\*(\d+)\*\* 个，分布在 \*\*(\d+)\*\* 个文件里", text)
    if not m_sites:
        bad.append("the totals line is gone from the page")
    elif (int(m_sites.group(1)), int(m_sites.group(2))) != (len(rows), len(by_file)):
        bad.append("page says %s sites in %s files; the tool counts %d in %d"
                   % (m_sites.group(1), m_sites.group(2), len(rows), len(by_file)))
    return bad


def check():
    r = reading()
    bad = problems(r["rows"])
    if bad:
        print("SKIP-LEDGER FAIL: %d problem(s)" % len(bad))
        for b in bad:
            print("  " + b)
        return 1
    print("SKIP-LEDGER OK: %d sites in %d files, every one with a stated reason"
          % (r["sites"], r["files"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.write:
        os.makedirs(os.path.dirname(PAGE), exist_ok=True)
        with open(PAGE, "w", encoding="utf-8") as f:
            f.write(render(reading()) + "\n")
        print("wrote %s" % os.path.relpath(PAGE, ROOT))
        return 0
    if a.check:
        return check()
    print(render(reading()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
