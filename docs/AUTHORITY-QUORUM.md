# Authority quorum: counting parties, not documents

`uibc_core/authority_quorum.py` answers one question the age check cannot: how
many *independent* parties stood behind an answer at the instant of the
decision, and what a record should say when there were fewer than the profile
requires.

## The rule in one paragraph

A profile declares `bounds` (seconds, with an optional `"*"` default) and
`quorum` (`k` per link, default 1). A link is `PASS` when at least `k` distinct
`attester` identifiers carry an answer dated at or before the decision and no
older than the bound. It is `FAIL` when enough distinct attesters answered but
fewer than `k` are inside the bound — something was asked and the answer aged
out. It is `INCONCLUSIVE` when fewer than `k` distinct attesters answered at
all, or when an answer is dated after the decision. A second answer from an
attester already counted replaces the first one: it is a refresh, not a second
opinion.

## Why distinct parties, when in-toto says "pieces of link metadata"

in-toto's `THRESHOLD` is "how many pieces of link metadata must be provided".
Read as documents, three copies of one attestation satisfy a threshold of three,
and the rule is satisfied by `cp`. Read as parties, a threshold asks for three
identities. The two readings differ on exactly the case a threshold exists for,
which is the case where one party is wrong. This module implements the second
reading and refuses an answer with no `attester` rather than merging anonymous
answers into a synthetic party.

This is the one place where the comparison table's `no_threshold` gap is
answered with code rather than a row in a table: the gap was "we have no field
that can express *k* independent attestations", and there is now a rule plus a
test that the wrong reading of it is caught.

## Numbers, with the command that produces each one

```
python tools/run_authority_quorum.py
quorum cases=24 agreed=24 rejected=5/5 states=FAIL=7,INCONCLUSIVE=9,PASS=8
python tools/prove_quorum_mutants.py
quorum mutants=5 caught=5 baseline_ok=True
python -m pytest tests/test_authority_quorum.py -q
17 passed
```

The five wrong readings written into `tools/prove_quorum_mutants.py`, and the
vectors that disagree with each:

| wrong reading | vectors disagreeing | first examples |
|---|---|---|
| count documents instead of attesters | 11 | `q04`, `q05`, `q06`, `q11` |
| a declared link with no answer passes | 2 | `q14`, `q19` |
| ignore the bound | 8 | `q04`, `q05`, `q11`, `q13` |
| pass one short of the quorum | 12 | `q03`, `q05`, `q06`, `q08` |
| report the best link, not the worst | 1 | `q14` |

The last row is the thinnest: a single vector separates "worst wins" from "best
wins", and it does so because that vector has one stale link beside one fresh
one. It is one case, not a family; a corpus that lost `q14` would stop testing
that aggregation.

## What this does not do

- It does not verify signatures and does not read a key directory. An `attester`
  is an opaque string; whoever calls it must have established that the
  identifier belongs to the party that answered. Identity binding is elsewhere
  in this repository, not here.
- It does not recurse across record sets. A quorum inside one profile says
  nothing about a second profile that references it.
- It does not model a threshold over *different kinds* of evidence (one
  signature and one timestamp, say); every attester is an interchangeable unit.
- It does not read a clock. Callers pass the decision instant, because the case
  that matters is the one where the same answers are re-counted later.

---

# 权威法定人数：数参与方，不数文件

`uibc_core/authority_quorum.py` 回答年龄检查回答不了的一件事：判定那一刻，一条答复背后站着**几个互相独立的参与方**；以及少于 profile 要求的数量时，记录应该说成什么。

## 一句话规则

profile 声明 `bounds`（秒，可带 `"*"` 默认）与 `quorum`（每条链路的 `k`，默认 1）。某链路上有至少 `k` 个**不同**的 `attester` 标识，其答复时间不晚于判定时刻、且不早于「判定时刻减去 bound」，则为 `PASS`。若答过的不同参与方已达 `k` 个、但落入期限内的不足 `k` 个，为 `FAIL`——问过，答复过期了。若不同的参与方总数本身就不足 `k`，或某条答复晚于判定时刻，为 `INCONCLUSIVE`。同一参与方的第二条答复替换第一条：那是刷新，不是第二份意见。

## 为什么数参与方，而 in-toto 写的是「几份 link metadata」

in-toto 的 `THRESHOLD` 是「必须提供几份 link metadata」。按文件读，一份证明复制三遍就满足阈值 3，规则被 `cp` 满足；按参与方读，阈值要的是三个身份。两种读法恰好在阈值存在的那个场景上分叉——一个参与方错了的场景。本模块实现第二种读法，并**拒绝没有 `attester` 的答复**，而不是把匿名答复合并成一个合成参与方。

这是竞品表里 `no_threshold` 那处缺口第一次用代码而不是用一行表格来回答：缺口原本是「我们没有任何字段能表达 k 份独立佐证」，现在有一条规则，外加一组测试证明「数文件」这种错读会被抓住。

## 数字（每条都带生成它的命令）

见上节代码块：24 条向量全部一致、5 条错误读法全部被抓住、17 条测试通过。五行变异表见上，其中「报最好而非最坏」只被 1 条向量区分——那是最薄的一行，语料一旦丢掉 `q14` 就不再检验这条聚合。

## 不做什么

- 不验签、不读密钥目录。`attester` 是不透明字符串，调用方负责确认该标识属于答复方。身份绑定在本仓别的模块，不在这里。
- 不跨记录集递归。一个 profile 内部的法定人数，对引用它的第二个 profile 什么也没说。
- 不建模「不同种类证据」的阈值（例如一份签名加一份时间戳）；每个 attester 是可互换的单位。
- 不读时钟。判定时刻由调用方传入，因为真正要测的正是「同一批答复在更晚时刻重数」。
