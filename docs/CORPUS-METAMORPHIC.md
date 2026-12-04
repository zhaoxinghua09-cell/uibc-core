# The corpus decides the verdict

## Where this comes from

`METAMORPHIC.md` ends with a sentence that is a promise it does not keep:

> It is also not yet run over the 58-case corpus. That needs the conformance runner
> to expose a transformed-input mode; today's relations run on the kernel directly,
> and the corpus-level version stays on the gap list rather than being claimed.

#664 made the *freshness kernel* stable under changes that must not matter. Nothing
made the *corpus verdicts* stable. Those are a different object: a corpus verdict is
produced by copying a package, verifying it, and judging the result, so it can move
for reasons the kernel cannot see - a row moved in a JSON array, an id renamed, a
neighbour deleted.

## The mechanism

`tools/run_conformance.py` is imported as a module (`importlib.util.spec_from_file_location`,
not `subprocess`), the `conformance/` tree is copied into a temporary directory,
the manifest is rewritten, the runner's `CONF` is pointed at the copy, and
`run_all(our_verifier)` is called. Each row's `verdict` - `PASS`, `FAIL`,
`INCONCLUSIVE` - is collected per id and per path.

`verdict` rather than `ok` is deliberate: in this corpus every case is `ok` (the
verifier agrees with the expectation), so `ok` is constant and any relation over it
holds vacuously. The verdicts are not constant - 52 `FAIL`, 5 `INCONCLUSIVE`, 1
`PASS` - so a relation over them can actually fail.

| relation | what must not move |
|---|---|
| `order` | reversing the manifest's case order must not move any verdict: the answer is a function of the package, not of a row's index |
| `relabel` | prefixing every id with `x` (paths untouched, compared by path) must not move any verdict: the verdict is about the bytes, not the label |
| `subset` | deleting `01` must not move the 57 that remain: a case is judged alone, and a neighbour's presence is not evidence about it |
| `repeat` | the same corpus twice must give identical verdicts |

And the control, which is the sharp part:

| control | what it proves |
|---|---|
| `control:path-decides` | two cases **whose verdicts differ** exchange paths, in place, no renaming. Each id must then report the other package's verdict. If a relabelled run and a path-swapped run are indistinguishable, `relabel` proves nothing |

Today it picks `01` (`INCONCLUSIVE`) and `06` (`PASS`) - the first pair that actually
disagrees. That pair is found by searching for a disagreement rather than hardcoding
`cases[0]`/`cases[1]`, because the first two cases of this corpus both happen to be
`INCONCLUSIVE`; swapping two identical verdicts would produce a control that passes
while blind, which is the failure mode this whole file exists to avoid.

## Today

```
order                  pass   verdicts under reversed order held over 58
relabel                pass   verdicts under relabelled ids held over 58
subset                 pass   dropped 01; 57 remaining verdicts unchanged
repeat                 pass   verdicts of two identical runs held over 58
control:path-decides   pass   01 INCONCLUSIVE<->06 PASS: each id now reports the other package's verdict
{"cases": 58, "controls": 1, "ok": 58, "relations": 4}
READY
```

## What this cannot do

- It cannot prove the corpus's *expectations* are right. It proves the verdicts do
  not depend on order, label, or neighbours - a verifier that answered `FAIL` for
  everything would satisfy all four relations, which is why the control needs two
  cases that disagree and why the baseline distribution is asserted in a test.
- It runs the corpus **as committed**. A package that is not in `conformance/cases`
  is not exercised here; that is `coverage_audit`'s and `readout`'s territory.- One case's removal is tested, not every case's; deleting all 58 one at a time is
  affordable but would take an hour of CI, and the claim being made - "a neighbour is
  not evidence" - is the same claim for each.

## 中文

`METAMORPHIC.md` 结尾那句其实是一句没兑现的承诺：语料级版本"留在缺口清单，不冒充已完成"。#664 让**新鲜度内核**在"本该无关的变化"下稳定，但**语料判词**是另一个对象：语料判词是"复制一个包、验证它、判断结果"产出的，它可以因为内核看不见的原因移动——JSON 数组里一行挪了位、一个 id 改了名、一个邻居被删掉。

机制：把 `tools/run_conformance.py` 当模块导入（`importlib`，不是 `subprocess`），把 `conformance/` 复制进临时目录、重写 manifest、把 runner 的 `CONF` 指向副本、调用 `run_all(our_verifier)`，按 id 与按 path 收每一行的 `verdict`。

**用 `verdict` 而不是 `ok` 是故意的**：本语料每例都是 `ok`（验证器与期望一致），`ok` 是常量，任何"关于 `ok` 的关系"都会真空成立。判词不是常量——52 `FAIL`、5 `INCONCLUSIVE`、1 `PASS`——所以关系才可能真的失败。

四条关系：`order`（manifest 反转）、`relabel`（id 前加 `x`，按 path 比）、`subset`（删 `01`，比余下 57）、`repeat`（两次一致）。对照 `control:path-decides`：挑**两条判词不同**的用例，交换它们的 path（不改名），每个 id 必须报出对方包的判词。

今日五条全响，`{cases 58, controls 1, ok 58, relations 4}`，`READY`。选中的是 `01`（`INCONCLUSIVE`）与 `06`（`PASS`）——是**搜出来的**第一对相异者，不是硬写的 `cases[0]`/`cases[1]`：本语料头两例恰好都是 `INCONCLUSIVE`，交换两个相同判词会造出一个"通过但瞎"的对照，而这个文件存在的理由正是躲开这种失效。

它做不到的是证明语料的**期望**对；它证明判词不依赖顺序、标签、邻居。一个对所有输入都答 `FAIL` 的验证器会完美满足四条关系——所以对照必须挑两条判词不同的用例，所以基线分布被固化成测试。它跑的是**已提交**的语料，不在 `conformance/cases` 里的包不在这里被检验，那是 `coverage_audit` 与 `readout` 的地盘。删例只测了一例，不是 58 例逐个——"邻居不是证据"对每一例是同一句话。
