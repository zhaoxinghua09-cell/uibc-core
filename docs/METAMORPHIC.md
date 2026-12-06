# Relations that must hold whatever the input was

## Where this comes from

A sibling project's round 24 added five metamorphic relations and one control, with
the control as the sharp part: *if the control does not fire, the whole check is
blind and the station fails.* A check that only asks "did anything change" goes
green when the harness stops looking.

That family of relations is missing here. #644 proved this repository's proofs can
fail; nothing proved its verdicts are **stable under changes that must not matter**.

## The judged subject

`uibc_core.authority_age.check_link` and `evaluate_links` - the freshness kernel.
Its verdicts are decided by time arithmetic, so the relations are about time.

| relation | what must not move |
|---|---|
| `shift-uniform` | moving the answer time and the decision time forward by the same amount (1, 30, 365 days, and backwards) must not move the state: the verdict is a function of the gap, not of where the calendar happens to be |
| `same-instant` | the same instant written `Z`, `+00:00`, `+08:00`, or with fractional seconds must give the same state and the same age |
| `boundary` | an age exactly at the bound passes, one second past fails - both sides required, so "always pass" and "always fail" both die |
| `rename-links` | renaming every link consistently across answers and bounds must not move the aggregate, because the kernel compares values, not literals |

And the control:

| control | what it proves |
|---|---|
| `control:not-blind` | shifting only the decision time past the bound must produce `FAIL`. If the harness cannot see the change it was built to see, every relation above is noise |

## Today

```
shift-uniform      pass   4 shifts, all PASS
same-instant       pass   4 spellings, all PASS at 86400s
boundary           pass   at bound PASS (2592000s), one second past FAIL (2592001s)
rename-links       pass   PASS vs PASS, states ('PASS', 'PASS')
control:not-blind  pass   fresh PASS, stale FAIL
{"relations": 4, "held": 4, "controls": 1}
READY
```

## Two things the relations turned up

- An answer that carries **no bound at all** is refused with `ValueError`, not read
  as fresh. That is now a test, because the alternative - treating "we have no rule
  for this link" as "this link is fine" - is the failure mode this repository keeps
  finding in other software.
- An answer dated **after** the decision is `INCONCLUSIVE`, never `PASS`: a negative
  age is a clock disagreement, not freshness. Also now a test.

## What this cannot do

It cannot prove the *rules* are right; it proves the verdict does not depend on
calendar placement, spelling, or link names. A kernel that answers `PASS` for
everything would satisfy `shift-uniform`, `same-instant` and `rename-links`
perfectly - which is exactly why `boundary` requires both a pass and a fail, and why
`control:not-blind` exists.

It runs on the kernel directly. The corpus-level version - the same question asked of
the 58 adjudicated packages instead of the freshness arithmetic - is
`docs/CORPUS-METAMORPHIC.md`: it imports the shipped runner as a module over transformed
copies of `conformance/`, and it does not inherit this file's "gap list" caveat.

## 中文

对手侧第 24 轮加了五条变形关系和一条对照，对照是尖的那部分：**对照不响，整个检查就是瞎的，站点必须失败**。只问"有没有变化"的检查，在测试台自己停止观察时会变绿。

这一族在本仓是缺的：#644 证明了本仓的**证明可以失败**，但没有东西证明本仓的**判词在"本该无关的变化"下稳定**。

被判的对象是 `authority_age` 的新鲜度内核——它的判词由时间算术决定，所以关系都是关于时间的：

- `shift-uniform`：把答复时间与决策时间同时平移（1、30、365 天，以及倒着平移）不得移动状态——判词是间隔的函数，不是日历位置的函数；
- `same-instant`：同一个瞬间写成 `Z`、`+00:00`、`+08:00`、带毫秒，必须给出同一状态与同一年龄；
- `boundary`：年龄恰好等于上界通过，超出一秒失败——两边都要，于是"永远通过"和"永远失败"都活不下来；
- `rename-links`：把每条链接一致地改名（答复与上界一起改）不得移动聚合判词，因为内核比的是值不是字面量；
- `control:not-blind`：只把决策时间推过上界必须产生 `FAIL`，看不见它本该看见的变化，上面四条全是噪声。

今日五条全响，`{relations 4, held 4, controls 1}`，`READY`。

关系顺带查出两件并固化成测试：**没有上界的答复被拒收**（`ValueError`），不是读成"新鲜"——把"这条链接没有规则"当成"这条链接没问题"，正是本仓在别家软件里反复找到的失效；**答复时间晚于决策时间判 `INCONCLUSIVE`**，负年龄是时钟分歧，不是新鲜度。

它做不到的是证明规则**对**；它证明判词不依赖日历位置、写法、链接名。一个对所有输入都答 `PASS` 的内核会完美满足前三条——所以 `boundary` 要求一边过一边败，所以有 `control:not-blind`。它跑在内核上；把同一个问题问到 58 个被判过的包上，是 `docs/CORPUS-METAMORPHIC.md` 那件事：它把本仓 runner 当模块在 `conformance/` 的变换副本上跑，不再继承这一份的"缺口"注脚。
