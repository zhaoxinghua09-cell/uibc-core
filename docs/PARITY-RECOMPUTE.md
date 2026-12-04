# One case is enough to audit one row

## Where this comes from

`parity_table` freezes this repository's answers over the 58-case corpus into
`docs/PARITY-TABLE.json`, binds it to the corpus by the sha256 of
`conformance/MANIFEST.sha256`, and binds it to itself by a digest over its rows.
That catches a hand-edited row and a swapped corpus.

What it never caught, because both halves are the same kind of run: the table was
**produced** by a full-corpus run and CI **re-checks** it with another full-corpus
run. If a verdict depended on its neighbours, the two runs would agree with each
other and with a wrong table, and nothing in the repository would see it.

#667 answered that for the corpus (`alone`, 58 cases judged in a corpus of one). This
asks it of the **published artefact**: does each *row* reproduce from its *own case*?

## The mechanism

For every row of `docs/PARITY-TABLE.json`, the case is copied on its own into a
temporary `conformance/` - no other package beside it - and the shipped runner answers
it. Then:

| check | what it says |
|---|---|
| `rows:same-set` | the recomputation answers exactly the rows the table publishes |
| `rows:verdict` | each row's verdict reproduces from the case alone |
| `rows:reasons` | each row's **reason-code set** reproduces too - a verdict-only comparison would miss a row that still says `FAIL` for the wrong reason |
| `digest:per-case` | the table's own digest, recomputed from the per-case answers, equals the published one |

The consequence is what makes it worth doing: **a stranger needs one case to audit one
row**, not the whole corpus. The table stops being "trust our run" and becomes 58
independently checkable claims.

Three controls, so the comparison cannot pass by being blind:

| control | what it proves |
|---|---|
| `control:verdict-move-seen` | one row's verdict replaced by another row's is named by `rows:verdict` |
| `control:reasons-move-seen` | one dropped reason code is named by `rows:reasons`; a verdict-only comparison says nothing, and this control fails if it does |
| `control:digest-binds-rows` | after the verdict move, the digest recomputed from the mutated rows differs. A digest that does not move binds nothing |

## Today

```
rows:same-set                  pass   58 published, 58 recomputed
rows:verdict                   pass   58 of 58 verdicts reproduce from the case alone
rows:reasons                   pass   58 of 58 reason sets reproduce from the case alone
digest:per-case                pass   digest f241eee6c0b2 recomputed case by case
control:verdict-move-seen      pass   row 01 moved INCONCLUSIVE -> PASS; rows:verdict named it
control:reasons-move-seen      pass   row 07 lost S4; rows:reasons named it
control:digest-binds-rows      pass   one row moved and the digest changed
{"digest": "f241eee6c0b2", "rows": 58, "verdicts": ["FAIL", "INCONCLUSIVE", "PASS"]}
READY
```

## A defect this turned up in my own first version

The first run reported `rows:reasons` failing for six rows - `07 ['S4'] -> []` and
five more - while every verdict reproduced. The cause was not the table: the helper
this module borrows from `corpus_metamorphic` (`_run`) kept `id`, `verdict`, `ok`
and `note` and **dropped `reported`**. The audit was comparing a published reason
set against a recomputation that had never collected one.

The fix was to carry `reported` through that helper. Worth writing down because the
failure mode is the one this repository keeps finding in other software: a check that
reports "six rows disagree" while measuring an empty field is not wrong about the
rows, it is wrong about itself - and if the six rows had happened to be empty, it
would have gone green.

## What this cannot do

- It cannot say the table is **right**. The answers are this repository's own runner's
  answers; if the runner is wrong the table is wrong the same way, and this file
  repeats that instead of implying agreement with the specification.
- It cannot catch a runner that is wrong **identically** in the full-corpus run and
  in the single-case run. It only separates "depends on context" from "does not".
- It does not exercise a foreign runner. `check_parity.py --actual` does that; this
  only makes the target auditable one case at a time.

## 中文

`parity_table` 把本仓在 58 例语料上的答案冻结成 `docs/PARITY-TABLE.json`，用 `conformance/MANIFEST.sha256` 的 sha256 绑到语料、用行摘要绑到自己。这能抓住手改一行、能抓住换了语料。

它从来没有抓住、因为两边都是同一种跑法：表是**全语料跑**产出的，CI 用**另一次全语料跑**复核它。如果某条判词依赖邻居，两次跑会彼此一致、也会与一张错的表一致，仓里没有任何东西看得见。

#667 为语料回答了这件事（`alone`，58 例各在"只有自己"的语料里判）。这一件问的是**已发布的产物**：每一**行**能不能从它**自己那一例**重算出来？

机制：对表里每一行，把那一例单独复制进临时 `conformance/`（旁边没有任何别的包），让本仓 runner 回答它，然后查四件事——行集合一致、判词一致、**理由码集合**一致（只比判词会漏掉"还是 FAIL 但理由错了"的行）、以及用逐例答案重算的**表摘要**与发布的一致。

后果才是它值得做的原因：**陌生人核一行只需一例**，不需要整个语料。这张表从"信我们那次跑"变成 58 条可以各自核对的主张。

三条对照：改掉一行的判词必须被 `rows:verdict` 点名；删掉一个理由码必须被 `rows:reasons` 点名（只比判词的比较在这里什么都不会说，那条对照就会失败）；改行之后的摘要必须随之改变，**不会动的摘要什么都不绑**。

今日七条全响，`{"digest": "f241eee6c0b2", "rows": 58}`，`READY`。

**我第一版自己的一个缺陷**：首跑 `rows:reasons` 报六行不符（`07 ['S4'] -> []` 等），而判词全部复现。原因不是表——本模块从 `corpus_metamorphic` 借的 `_run` 只保留 `id/verdict/ok/note`，**把 `reported` 丢了**。审计在拿发布过的理由集，去比一个根本没收集理由的重算。修法是把 `reported` 透出来。写下来是因为这个失效正是本仓在别家软件里反复找到的那一类：一个报"六行不符"、却在量一个空字段的检查，对那六行没错，是**对自己**错了——而那六行若恰好是空的，它就会变绿。

它做不到的：说这张表**对**（答案是本仓 runner 的答案，runner 错表就错，文件里照写不冒充与规范一致）；抓住"全语料跑与单例跑以同样方式错"的 runner（它只分得开"依赖上下文"与"不依赖"）；它不跑外来 runner（那是 `check_parity.py --actual`），它只是把靶子做成可以一例一例核。
