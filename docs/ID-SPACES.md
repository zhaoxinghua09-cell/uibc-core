# One id space, one owner of each id

## The failure this answers

A sibling project's round 23: two records claimed the same id, nothing refused
them, references were resolved through a dict built from the record set, and the
verdict flipped with the order of the array.

```
wrong twin first   -> pass
wrong twin last    -> fail F11
```

The judge's answer was decided by which duplicate came later in the file. That is
not a property of the record; it is a property of the sort order of a JSON array.
Any fixture set with one duplicated row could flip silently, and `disagreed=0`
would still print.

This repository has the same shape in four places, each a list projected into a
dict or a set: case directories (`conformance/cases/<id>-...`), oracle case names
(`conformance/oracle/cases/`), check ids (`conformance/coverage.json`), reason
codes (`docs/CLAIM-REASONS.json`).

## What is built

`uibc_core/id_space.py` checks:

| check | meaning |
|---|---|
| `space:unique:<space>` | within each of the four spaces, no id appears twice |
| `space:prefix` | a case id is the directory name before the first dash, so two directories sharing it are one id claimed twice |
| `space:disjoint` | no string may name both a case and an oracle case - otherwise "17" means two things depending on which reader asked |
| `pairs:resolve` | every case id a check claims resolves to exactly one directory |
| `coverage:shape` | a claimed id that is not a string is named, not crashed on |
| `control:duplicate-detected` | a set known to hold a duplicate must be reported, with the id named |
| `control:order-invariance` | a twin must resolve to nothing in either order, so order cannot decide a verdict |

The second control is the one that matters. A resolver that keeps the last of two
twins passes every uniqueness check on a clean tree and still flips a verdict on a
dirty one; so the audit re-runs the dirty case on a planted pair, in both orders,
and requires the answer `None` twice.

Today: **58 case directories, 30 oracle cases, 19 check ids, 4 reason codes, 0
twins, 52 claimed ids each resolving to one directory, both controls fire, READY.**

## What this cannot do

It cannot make a duplicated fixture set *judgeable*; it makes it **refused**. The
answer to "which of the two twins did you mean" is not a guess, it is a refusal
naming both. That is weaker than a resolver that knows, and stronger than one that
silently picks - and this page is about the second.

It also does not renumber or merge ids. If a real collision appears the audit
names it and stops; deciding which record is the record is a human act.

## 中文

对手侧第 23 轮：两条记录共用一个 id，没有任何东西拒收；引用经一个由记录集构建的 dict 解析，于是判定随数组顺序翻转——"错的那条在前"给 pass，"在后"给 fail。判词由"哪条重复在文件里更靠后"决定，那不是记录的性质，是 JSON 数组排序的性质。任何有一行重复的夹具集都可能静默翻转，而 `disagreed=0` 照样打印。

本仓同一形状有四处，每处都是一个列表投影成 dict 或 set：用例目录（`conformance/cases/<id>-...`）、oracle 用例名、检查 id（`coverage.json`）、理由码（`CLAIM-REASONS.json`）。

`uibc_core/id_space.py` 查七类：四个空间各自内部不得重名；用例 id 取目录名第一个横杠之前，两个目录共享前缀就是"一个 id 被两个案例认领"；用例 id 与 oracle 名不得同形（否则 "17" 随问的人不同指两个东西）；每条检查声明的用例 id 必须恰好解析到一个目录；不是字符串的声明被点名而不是抛栈；另加两条对照——植入的重复必须被报出并点名，以及**同一个 twin 在两种顺序下都必须解析为空**，这样顺序就决定不了判词。

第二条对照是关键：一个"后者覆盖前者"的解析器，在干净树上能通过所有唯一性检查，在脏树上照样翻转判词。所以审计把脏情形在植入的一对上重跑一遍、两种顺序都跑，要求两次都是 `None`。

今日：58 个用例目录、30 个 oracle 用例、19 个检查 id、4 个理由码、0 个 twin、52 条声明的用例 id 各解析到一个目录，两条对照全响，`READY`。

它做不到的是让重复的夹具集**可判**——它让重复**被拒收**。"你指的是哪一条"的答案不是猜，是点名两条然后拒绝。这比"知道"弱，比"静默挑一条"强，而这一页说的是后者。它也不重编号、不合并："哪一条才是那条记录"是人的动作。
