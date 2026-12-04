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
| `alone` | **each** of the 58 cases, run in a corpus of one (only its own package on disk), must get the verdict it got among 57 neighbours - the per-case form of `subset`, at 1/57 the cost |

And the controls, which are the sharp part:

| control | what it proves |
|---|---|
| `control:path-decides` | two cases **whose verdicts differ** exchange paths, in place, no renaming. Each id must then report the other package's verdict. If a relabelled run and a path-swapped run are indistinguishable, `relabel` proves nothing |
| `control:one-case-move-seen` | one entry of the verdict map is moved to another case's verdict, and the comparison must name it. If a single move went unseen, `alone` would be blind - it would pass on a map that never changes |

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
alone                  pass   58 cases judged alone agree with the corpus verdict (verdicts seen: FAIL, INCONCLUSIVE, PASS)
control:path-decides   pass   01 INCONCLUSIVE<->06 PASS: each id now reports the other package's verdict
control:one-case-move-seen pass   case 01 moved INCONCLUSIVE -> PASS and the comparison named it
{"cases": 58, "controls": 2, "ok": 58, "relations": 5}
READY
```

`alone` is the honest form of what the first version of `subset` only claimed once. The
earlier document said "one case's removal is tested, not all 58 one at a time: 58 runs
would cost an hour of CI". Running *each case in a corpus of one* costs 58 single-case
verifications with one package copied per run, not 58 full-corpus runs - and it is a
stronger statement, because it does not depend on which case was deleted. A verifier
that let a neighbour's presence change a verdict would move at least one of the 58, and
`control:one-case-move-seen` proves the comparison would name that move rather than
average it away.

## What this cannot do

- It cannot prove the corpus's *expectations* are right. It proves the verdicts do
  not depend on order, label, or neighbours - a verifier that answered `FAIL` for
  everything would satisfy all five relations, which is why the controls need two
  cases that disagree and why the baseline distribution is asserted in a test.
- It runs the corpus **as committed**. A package that is not in `conformance/cases`
  is not exercised here; that is `coverage_audit`'s and `readout`'s territory.
- `alone` proves a case does not depend on **which other cases are present**. It cannot
  prove a case depends only on its own bytes - a verifier that read a file outside
  `conformance/cases` would still escape; every package this corpus names lives inside
  it, so that is the boundary of the claim, not a hole in it.

## 中文

`METAMORPHIC.md` 结尾那句其实是一句没兑现的承诺：语料级版本"留在缺口清单，不冒充已完成"。#664 让**新鲜度内核**在"本该无关的变化"下稳定，但**语料判词**是另一个对象：语料判词是"复制一个包、验证它、判断结果"产出的，它可以因为内核看不见的原因移动——JSON 数组里一行挪了位、一个 id 改了名、一个邻居被删掉。

机制：把 `tools/run_conformance.py` 当模块导入（`importlib`，不是 `subprocess`），把 `conformance/` 复制进临时目录、重写 manifest、把 runner 的 `CONF` 指向副本、调用 `run_all(our_verifier)`，按 id 与按 path 收每一行的 `verdict`。

**用 `verdict` 而不是 `ok` 是故意的**：本语料每例都是 `ok`（验证器与期望一致），`ok` 是常量，任何"关于 `ok` 的关系"都会真空成立。判词不是常量——52 `FAIL`、5 `INCONCLUSIVE`、1 `PASS`——所以关系才可能真的失败。

四条关系 + 一条逐例关系：`order`（manifest 反转）、`relabel`（id 前加 `x`，按 path 比）、`subset`（删 `01`，比余下 57）、`repeat`（两次一致）、`alone`（**每一例**各放进"只有它自己"的语料里跑一遍，只复制它自己的包，判词必须与它在 57 个邻居中时相同）。两条对照：`control:path-decides`（挑**两条判词不同**的用例交换 path、不改名，每个 id 必须报出对方包的判词）、`control:one-case-move-seen`（把判词表里一条改成另一例的判词，比较器必须点名，否则 `alone` 是瞎的）。

今日七条全响，`{cases 58, controls 2, ok 58, relations 5}`，`READY`。`01`（`INCONCLUSIVE`）与 `06`（`PASS`）是**搜出来的**第一对相异者，不是硬写的 `cases[0]`/`cases[1]`：本语料头两例恰好都是 `INCONCLUSIVE`，交换两个相同判词会造出一个"通过但瞎"的对照，而这个文件存在的理由正是躲开这种失效。

`alone` 是第一版 `subset` 只敢说一次的"邻居不是证据"的诚实形式。上一版文档写过"58 例逐个删要花一小时 CI"——但**把每一例单独放进只有它自己的语料**，成本是 58 次单例验证、每次只复制一个包，不是 58 次全语料跑；而且这个说法更强，因为它不依赖"删掉的是哪一例"。一个让邻居影响判词的验证器至少会让 58 例里有一例移动，`control:one-case-move-seen` 证明比较器会点名这一处而不是把它平均掉。

它做不到的是证明语料的**期望**对；它证明判词不依赖顺序、标签、邻居。一个对所有输入都答 `FAIL` 的验证器会完美满足五条关系——所以对照必须挑两条判词不同的用例，所以基线分布被固化成测试。它跑的是**已提交**的语料，不在 `conformance/cases` 里的包不在这里被检验，那是 `coverage_audit` 与 `readout` 的地盘。`alone` 证明的是"一例不依赖有哪些别的例在"，不能证明"一例只依赖自己的字节"——读 `conformance/cases` 之外文件的验证器仍会漏过，而本语料点名的每个包都在里面，所以那是这条主张的边界，不是它的洞。
