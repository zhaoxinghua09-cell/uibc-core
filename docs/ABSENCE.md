# Absence is not provable

RFC 6962 proves membership. It cannot prove that a leaf is **not** in a log —
whatever tree you show me, the leaf might sit in a subtree you did not give me —
and every log built on it inherits that limit. Rekor and in-toto's transparency
logs offer inclusion and consistency proofs; neither can answer "was this ever
logged" with a proof.

The honest answer, then, is the repository's third value: **INCONCLUSIVE**. The
mistake worth naming is the upgrade — reading *I searched the copy I hold and did
not find it* as *it is not in the log*. `uibc_core/absence.py` keeps the two apart
and measures the gap.

## The two things a search can say

`search(leaf, leaves)` returns exactly one of:

- `(PRESENT, index)` — the leaf is in this copy, at that index;
- `(ABSENT_FROM_COPY, None)` — not in this copy.

There is no `ABSENT`. A caller that wants one must write it itself, and the tests
measure how often that guess is wrong.

## Why "not in my copy" is not "not in the log"

Three cases, all of them INCONCLUSIVE and each with its own reason string:

| case | why the copy cannot speak |
|---|---|
| the trusted head covers more leaves than the copy | the copy is not the log |
| the log grew after the copy was fetched | a leaf absent here may have been appended since |
| an ordinary complete copy | no Merkle proof can establish absence |

## Numbers

```
python tools/run_absence.py
present leaves named: 27/27
missing leaves: naive says ABSENT 9/9, this module says INCONCLUSIVE 9/9
stale-copy verifier claims absence in 3/3 truncated copies, 4/4 grown logs
absent-from-copy claims kept inconclusive: 9/9
```

Across sizes 1 to 10 000: three positions per size, 27 present leaves found where
they are; nine missing leaves where the naive verifier answered ABSENT every time
and this module answers INCONCLUSIVE every time. A verifier built on a truncated
or grown copy claims absence in 3 of 3 and 4 of 4 of those cases — that is the
whole failure mode, quantified.

The third value is not decoration. "We could not tell" and "no" are different
facts, and a system that merges them will, sooner or later, tell a reader that
something was never logged when it was.

---

# 缺席不可证明

RFC 6962 能证明成员，证不了**不在**——你给我的树，那片叶子可能就在你没给的子树里——建在它上面的一切账都继承这个界限。Rekor 与 in-toto 的透明账提供包含证明与一致性证明，两者都无法用一份证明回答「这条有没有被记过」。

所以诚实的答案是本仓的第三个值：**INCONCLUSIVE**。值得点名的错误是那个**升格**——把「我搜了我手上这份，没搜到」读成「它不在账里」。`uibc_core/absence.py` 把两者分开，并把差距量出来。

## 搜索能说的两句

`search` 只回两种：`(PRESENT, index)` 在、在第几个；`(ABSENT_FROM_COPY, None)` 不在这一份。**没有 `ABSENT`**。想要这个值的人得自己写，测试会量出这个猜测错得多频繁。

## 为什么「不在我这份」不是「不在账里」

三种情形，全是 INCONCLUSIVE，各带自己的理由：受信树头比这份大（这份不是账）；取回后账又长了（不在这一份的可能后来被追加）；完整的普通一份（任何 Merkle 证明都立不住缺席）。

## 数字

1 到 10000 的九个规模，每个规模三个位置：27 片在场的叶子全部点名到位；9 片缺失的叶子，朴素验证器九次都说 ABSENT，本模块九次都说 INCONCLUSIVE。建在截断或已增长副本上的验证器，在 3/3 与 4/4 的这类情形里宣称缺席——这就是全部失败模式，被量化了。

第三个值不是装饰。「我们判不出」和「否」是两件事，把两者合并的系统迟早会告诉读者某样东西从没被记录过，而其实记录过。
