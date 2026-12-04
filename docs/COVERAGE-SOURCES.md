# Two statements about one corpus, reconciled

The repository publishes, twice, which case exercises which check:

- `conformance/coverage.json` — built from the case set, per check: `cases`
  (corpus ids) and `oracle_cases` (oracle names);
- `conformance/oracle/grounds.json` — per oracle case, which check it makes
  fail, written from the basis table.

They come from different tools and different inputs. Nothing compared them
until `uibc_core/coverage_audit.py`. A disagreement between them is a fact about
this repository, not a matter of taste, and it is exactly the kind of fact that
survives review because both files look internally consistent.

## What is reconciled

| check | meaning |
|---|---|
| `cases:exist` | every corpus id named by either table exists as `conformance/cases/<id>-*` |
| `oracle-cases:exist` | every oracle case named exists as `conformance/oracle/cases/<name>` |
| `ids:known` | grounds names no check id the coverage table does not carry |
| `pair:<id>` | for every check: coverage's `oracle_cases` equals the set of oracle cases grounds assigns to it |
| `totals:covered` | `covered` equals the number of rows with at least one corpus case |
| `totals:checks` | `checks` equals the number of rows |
| `totals:oracle` | `oracle_checks` equals the number of rows naming an oracle case |
| `exercised:somewhere` | no check is exercised by neither table |
| `oracle:covers-all` | no check has a corpus case but no oracle case |

Any `fail` → `BLOCKED`. Unreadable tables → `UNKNOWN`, also `BLOCKED`.

## Today's reading

```
19 pair checks, all pass
{"checks": 19, "covered": 16, "oracle_cases": 20, "cases": 58}
READY
```

19 checks, 16 exercised by the 58-case corpus, all 19 by the 20 must-reject
oracle cases, and the two tables agree about every one of them.

Note what "covered: 16" does **not** mean: it means 16 checks have at least one
corpus case. It is not a statement about the three that do not, beyond their
having an oracle case. Saying more would be the kind of inflation this page
exists to prevent.

## What this cannot do

It cannot tell whether either table is *right* — only whether they agree with
each other and with the tree on disk. Both could be wrong in the same way. What
it does guarantee is that they cannot drift apart silently, and that a
disagreement arrives with the id and both sets attached instead of a count.

## 中文

仓库把"哪个用例检验哪一条检查"公布过两次：`conformance/coverage.json`（按检查列 `cases` 与 `oracle_cases`）与 `conformance/oracle/grounds.json`（按 oracle 用例说明它让哪条检查失败）。两者由不同工具、不同输入生成，此前**没有任何东西在比对它们**——而两者各自内部都看着自洽，正是那种能过审查的分歧。

`uibc_core/coverage_audit.py` 对账九类：用例是否真实存在于各自目录、grounds 是否引用了 coverage 没有的检查 id、逐检查两表的 oracle 用例集合是否相同、三个合计数是否与行对得上、有没有哪条检查两边都没被检验过。

今日读数：19 条逐检查比对全过；`{19 checks, 16 covered, 20 oracle cases, 58 cases}`，`READY`。

注意"covered 16"**不**代表别的：它只说 16 条检查有至少一个语料用例，不说另外三条如何（它们各有 oracle 用例）。多说一句就是这一页要防的吹大。

它做不到的是判断两表**对不对**——只能判断它们彼此一致、且与磁盘上的树一致。但分歧再也无法静默发生，而且分歧带着检查 id 和两边的集合到来，不是一个计数。
