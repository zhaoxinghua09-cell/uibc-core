# A tree head a stranger can check without our files

Every record in this repository that ends in a Merkle root ends in a number the
reader has to take on our word unless they hold the leaves. `tlog.py` could
build the tree and prove consistency; it could not prove that **one leaf** was
in it to someone who has only the head and the size. That is the smaller,
sharper claim a stranger actually makes: "show me my receipt is in your tree."
It is `inclusion_proof` and `verify_inclusion_standalone` now.

## The claim, stated so it can fail

Given a tree size `n`, a leaf index `i`, a leaf hash `h`, a head `r` and an
audit path `p`, the verifier decides whether `h` sits at `i` in a tree of `n`
leaves whose root is `r`. It does not see the other leaves. It is written from
RFC 6962's audit-path procedure rather than by replaying our own generator,
because a verifier that only agrees with the generator that produced the proof
says nothing about a proof that came from somewhere else.

## Numbers

```
python tools/run_tlog_inclusion.py
inclusion cases=248 held=153 forged=95 agree=248 mutants_caught=2/2
  forgeries_accepted=none
  no-right-edge-test     caught valid_proofs_refused=20
  swapped-order          caught valid_proofs_refused=152
```

153 positive cases are every index of every size from 1 to 17 — the range
matters because RFC 6962 splits at the largest power of two below `n`, and the
awkward shapes are exactly the sizes that are not powers of two. 95 forgeries
are six edits of the same proofs: swap two path nodes, drop the last node,
flip one byte of a node, present a different head, present a different leaf,
claim the neighbouring index. All 95 are refused.

## Two wrong verifiers, measured

`no-right-edge-test` keeps only `fn & 1` and drops `fn == sn`. It is correct for
every subtree that is a power of two, which is why it survives a corpus that
only tests sizes 4 and 8. On an unbalanced tree a leaf can be the last node of
its subtree without being a right child; 20 valid proofs are then refused
(3-leaf index 2, 5-leaf index 4, 9-leaf index 8, and so on). `swapped-order`
hashes the sibling on the wrong side and refuses 152 of 153. A mutant nothing
refuses would be a rule the corpus cannot speak about, so each mutant is
required to refuse at least one valid proof.

## One thing this does not establish, said plainly

The audit path binds **(index, root)**. It does not bind the **size**: the same
path can reduce to the same root under two different sizes when the extra leaf
falls outside the path, and a verifier holding only the path cannot rule that
out. My first version of the vectors counted "size + 1, same proof" as a
forgery; 12 of them verified, and the correct conclusion was that the
expectation was wrong, not the verifier. That case is now written down here
instead of being asserted as a property the algorithm does not have.

What remains true: a stranger can now check membership of a leaf against a
head we published, without holding our tree. What remains missing is a head
that an operated log has included — that is a log to be in, not a verifier to
write, and it is still absent.

---

# 一个不拿我们文件也能核的树头

本仓凡是收在 Merkle 根上的记录，读者不持有叶子就只能信我们说的数。`tlog.py` 会建树、会证一致性，但**证明某一个叶子在树里**——只给树头与树大小，给不出。而这正是陌生人真正会提的、更小也更利的那句话：「证明我这张回执在你的树里」。现在有了 `inclusion_proof` 与 `verify_inclusion_standalone`。

## 把主张说到可以失败

给定树大小 `n`、叶子下标 `i`、叶子哈希 `h`、树头 `r`、审计路径 `p`，验证器判定「`h` 在 `n` 叶、根为 `r` 的树里位于 `i`」，且看不到其他叶子。实现是照 RFC 6962 的审计路径过程写的，不是重放我们自己的生成器——只跟生成器一致的验证器，对别处来的证明什么也没说。

## 数字

见上：153 条阳性用例覆盖 1 到 17 的每个大小的每个下标（这个范围重要，因为 RFC 6962 在「小于 n 的最大 2 的幂」处分裂，别扭的形状恰好是非 2 的幂的大小）；95 条伪造是同一批证明的六种改动（交换两个路径节点、去掉最后一个节点、翻转一个节点的一个字节、换树头、换叶子、改称相邻下标），**全部被拒**。

## 两个错验证器，是测出来的不是写出来的

`no-right-edge-test` 只留 `fn & 1`、去掉 `fn == sn`：对每个 2 的幂子树都正确，所以只测 4 和 8 的语料抓不到它；在非平衡树上，叶子可以是子树的最后一个节点而不是右孩子，此时它会**拒掉 20 条合法证明**（3 叶下标 2、5 叶下标 4、9 叶下标 8 等）。`swapped-order` 把兄弟节点哈希到另一侧，拒掉 153 条里的 152 条。没有任何合法证明被它拒的变异体，等于语料说不出话的规则，所以每个变异体都要求至少拒掉一条。

## 一件它不保证的事，直说

审计路径绑定的是**（下标, 树头）**，不绑定**树大小**：当多出来的叶子落在路径之外时，同一条路径可以在两个大小下归约到同一个根，只拿路径的验证器无法排除。我第一版向量把「大小 +1、证明不变」当作伪造，结果 12 条竟然通过——正确结论是**期望写错了**，不是验证器错了。这条现在写在这里，而不是被当成算法本来就有的性质去断言。

仍然成立的是：陌生人现在可以不拿我们的树，只拿我们公布的树头，核一个叶子在不在。仍然缺的是**一本收录了这个树头的运营账**——那需要一本可加入的账，而不是再写一个验证器，而这本账至今没有。
