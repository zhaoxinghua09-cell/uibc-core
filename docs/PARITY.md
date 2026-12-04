# Parity against the real corpus

The previous change judges a foreign runner's **mechanics** on a three-valued
rule small enough to implement twice by hand. That proves the contract is
checkable; it never asks whether an outside implementation reaches the same
verdicts on the real cases.

This does, and it is careful about what the answer means.

## The table

`docs/PARITY-TABLE.json` is produced by `tools/build_parity_table.py`, which runs
this repository's own runner over the committed corpus and freezes the answers:

```
58 cases   INCONCLUSIVE 5   PASS 1   FAIL 52
digest  over the rows         f241eee6c0b2…
corpus  sha256(MANIFEST.sha256) 18b58930232d…
```

**It is a parity target, not a truth claim**, and the file says so in its own
`about` field: if our runner is wrong, the table is wrong the same way. What the
table buys is that divergence becomes *visible and nameable* instead of a
percentage nobody can act on.

## What the comparison enforces

| check | meaning |
|---|---|
| `corpus:bound` | the table's recorded manifest sha256 equals the corpus in this tree |
| `table:digest` | the rows still hash to the digest recorded at build time |
| `coverage:missing` | every case in the table was answered |
| `coverage:extra` | no case was answered that the table does not hold |
| `verdict:<id>` | the same verdict as the table |
| `reasons:<id>` | the same reason-code set — not the same prose |

Any `fail` → `BLOCKED`; any `unknown` → `BLOCKED`; all pass → `READY`.

Two things are refused on purpose, both of which a lenient harness would let
through:

- **editing a row by hand.** The digest is over `[id, verdict, sorted(reasons)]`;
  changing one row breaks it, so a table cannot be quietly adjusted to match
  whatever a submission produced.
- **measuring against another corpus.** The table names the sha256 of
  `conformance/MANIFEST.sha256`. Regenerate the corpus and the comparison
  refuses until the table is rebuilt — because a parity number against an
  unknown corpus is a number about nothing.

## Usage

```
python tools/build_parity_table.py                 # freeze the table
python tools/check_parity.py --actual answers.json # compare a runner's answers
```

`answers.json` is `{"rows": [{"id": "01", "verdict": "INCONCLUSIVE", "reported": []}, ...]}`
or the same shape with `cases`, or bare triples. A foreign runner that writes
`run_conformance.py`'s own JSON shape can be compared without translation.

## What this does not do

It does not establish that the specification and the corpus agree. Only a
third-party judgement, or an argument from the spec text, can do that. It also
does not reward a runner for being close: five of six verdicts right is
`BLOCKED`, with the sixth named.

## 中文

上一件判的是外国 runner 的**机制**（一条玩具规则，能手写两遍）。它证明契约可判，但从不回答"外部实现在真用例上是不是给出同样的判定"。

这一件回答它，并且对答案的含义很小心。

**表怎么来**：`tools/build_parity_table.py` 跑本仓自己的 runner、冻结 58 个用例的答案——`INCONCLUSIVE 5`、`PASS 1`、`FAIL 52`，行摘要 `f241eee6c0b2…`，语料绑定 `sha256(MANIFEST.sha256)=18b58930232d…`。

**它是"对齐目标"不是"真值主张"**，这一点写在文件自己的 `about` 字段里：我们的 runner 错了，表就跟着错。表买到的是**分歧可见、可点名**，而不是一个没人能处理的百分比。

**判什么**：语料绑定（表里记的 manifest sha 必须等于本树的语料）、行摘要（手工改过一行就断）、覆盖（表里每个用例都答了，且没多答表外的）、逐用例判定、逐用例理由码集合（不是散文）。任一 `fail`/`unknown` → `BLOCKED`；全过 → `READY`。

**故意拒绝两种宽松**：一是手工改行让表去迁就提交结果（摘要会断）；二是拿未知语料比（表点名了 manifest 的 sha256，换语料就得重建表，否则这个对齐数字说的不是任何东西）。

**它不能做什么**：不能证明规格与语料一致——那要第三方判定或从规格文本论证。也不给"差不多"任何分数：六个判定对了五个，仍然 `BLOCKED`，第六个被点名。
