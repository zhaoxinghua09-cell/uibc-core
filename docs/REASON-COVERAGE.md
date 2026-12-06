# 16 of 19 is a claim, not a sentence

## The number everyone quotes

`conformance/coverage.json` says this corpus exercises 16 of 19 checks and names the other
three as uncovered, each with a reason. That figure is repeated in the paper, in the
status receipts and in this family's reports.

Nothing re-derived it from a run. `tools/conformance_coverage.py` wrote the table once;
every later document copied it. So a case could be edited or a verdict path changed, one
check could stop being exercised, and the documents would keep saying **16/19** while the
corpus said 15 - and the smaller the loss, the less likely anyone notices.

## What is checked

The corpus is run live, and its emissions are set against the table:

| check | what it says |
|---|---|
| `checks:declared` | the table declares 19 ids and they are unique |
| `emitted:within-declared` | every reason code a case emits is one of the 19 declared. A code emitted but never declared is a reason nobody named - and `S0`, the validator-crashed fallback, appearing here would mean the corpus contains a crash |
| `table:cases-emit-their-check` | for each check, the cases the table **credits** with it must actually emit it - 57 case/check pairs, all verified |
| `unexercised:named` | declared minus emitted must equal the `uncovered` list. Not "at most": **equal**. A check that quietly stops being exercised enters that set, and the documents stay right only because this fails |
| `totals:covered-count` | `totals.covered` must equal the size of the exercised set |

## Controls

| control | what it proves |
|---|---|
| `control:undeclared-code-seen` | an emitted `S77` must be named |
| `control:lost-code-seen` | dropping every `S1` emission must make `unexercised:named` fail **and name `S1`** |

The second one is the point: the check that would catch a real coverage loss is itself
shown to be able to fire, on data this repository actually has.

## Today

```
checks:declared                  pass   19 declared check ids, 19 unique
emitted:within-declared          pass   16 distinct codes emitted, all 19 declared
table:cases-emit-their-check     pass   57 case/check pairs in the table all emit their code
unexercised:named                pass   16 of 19 checks exercised; never emitted: S16, S19, S9
totals:covered-count             pass   totals.covered 16 versus 16 exercised
control:undeclared-code-seen     pass   an emitted S77 was named
control:lost-code-seen           pass   dropping every S1 emission made unexercised:named fail and name it
{"cases": 58, "checks": 19, "exercised": 16, "unexercised": ["S16", "S19", "S9"]}
READY
```

The three that are never emitted are the ones the coverage table already explains: `S9`
needs a pinned head from out of band, `S16` needs an RFC 3161 token from outside the
package, `S19` needs state across packets. Their oracle cases exist
(`oracle-s09-rollback-pin`, `oracle-s16-token-byte`, `oracle-s19-stale-state`); whether
those pass is `coverage_audit`'s and `parity_table`'s business, not this file's.

## What this cannot do

- It counts **emissions**, not correctness. A check firing for the wrong reason counts as
  exercised; the reason-locator file is what keeps the reason addressed to bytes.
- It says nothing about whether the three uncovered checks **work** - only that this
  corpus never reaches them, which is what "uncovered" was supposed to mean.
- It binds the corpus to the **table**, not to the specification. If the table itself is
  wrong about which case tests which check, `table:cases-emit-their-check` will agree with
  it as long as the run matches the table's claim.

## 中文

`conformance/coverage.json` 说这套语料覆盖 19 项检查中的 16 项，另 3 项列为 uncovered 并各给理由。这个数字被论文、状态回执、本族报告反复引用。

但**没有任何东西从一次运行里重新算过它**。`tools/conformance_coverage.py` 写了一次表，之后的文档都在抄。于是某个用例被改、某条判定路径被改、某一项检查悄悄不再被触发，文档会继续说 **16/19** 而语料其实只剩 15——**丢得越少，越没人看得见**。

这一件：现场跑语料，把实际发出的理由码与表对起来。五条检查——声明 19 个且唯一；发出的码必须都在声明之内（`S0`＝验证器崩溃的兜底条目，若出现在这里就意味着语料里有一例崩了）；**表里 credited 给某检查的用例必须真的发出该码**（57 个 case/check 对全部核对）；**声明减实发必须等于 uncovered 列表——是"等于"不是"至多"**（某项悄悄不触发就会进这个集合，文档能保持正确只因为这里失败）；`totals.covered` 必须等于实发集合大小。

两条对照：一个凭空发出的 `S77` 必须被点名；把 `S1` 的所有发出删掉，`unexercised:named` 必须失败**并点出 `S1`**——**用于抓真实覆盖下降的那条检查，先在真有数据上被证明能开火**。

今日七条全响。从未发出的三项正是表里已解释的那三项：`S9` 需要带外钉住的链头、`S16` 需要包外的 RFC 3161 token、`S19` 需要跨包状态。它们的 oracle 用例都在；那些过不过，是 `coverage_audit` 与 `parity_table` 的事，不是这一件。

它做不到的：数的是**发出次数**不是正确性（错误理由的触发也算被覆盖，理由到字节是 reason-locator 的事）；说不出那三项检查**能不能工作**，只说出这套语料到不了它们——而这正是 "uncovered" 本该的意思；绑的是语料与**表**，不是语料与规范——表若把某用例错记在某检查名下，只要运行与表的说法一致，这条检查会同意它。
