# One archive, two claims

A reader holding a zip and a tree head asks two things, and until now the
repository answered them in two calls a caller could skip one of:

1. *did anything change inside this archive?* — the bound receipt from #648;
2. *was this archive in the log you published?* — the inclusion proof from #647.

`uibc_core/packet_chain.py` answers both in one call and will not let either
half be dropped. That matters because the two halves fail in different directions:

- **binding only** passes a packet that is nowhere in the log — a packet is
  internally consistent whether or not it was ever published;
- **inclusion only** cannot say *which member changed* when one did, so a
  tampered archive and a never-logged one return the same bare `false`.

Measured, on the 4 forgeries below: binding-only accepts **3 of 4**; the pair
refuses **4 of 4**.

## The leaf

The log entry commits to the **archive bytes**, not to `packet_digest`. The
digest covers every member *except* the receipt, so a receipt-only swap leaves
it untouched while the archive changed; hashing the bytes makes the entry speak
about the file a reader holds.

## Numbers

```
python tools/run_packet_chain.py
packets in head: 37/37 archives with their own proof verify
forgeries refused: 4/4
binding-only accepts 3/4 forgeries; log-only accepts 0/4
```

37 archives across sizes 1, 2, 3, 5, 9 and 17, every index at every size. The
four forgeries are: a tampered member with the original proof; a neighbouring
packet with that packet's own proof; the same packet with a proof drawn from a
different head; and no proof at all. The first is caught by the binding side and
named by member; the other three by the inclusion side.

`log-only` accepts none of these four, and that is the honest reading: with the
leaf over the archive bytes, a proof is not easier to fake than a receipt. What
`log-only` loses is the *diagnosis*, not the refusal — which is why the function
returns `binding` and `inclusion` separately instead of one boolean.

---

# 一个压缩包，两句话

拿着一个 zip 和一个树头的人要问两件事，此前仓里分两次回答，调用方可以只做一半：

1. *这个包里有没有东西变了？*——#648 的绑定回执；
2. *这个包在不在你公布的账里？*——#647 的包含证明。

`uibc_core/packet_chain.py` 一次回答两句，且不许丢掉任一半。因为两半的失败方向不同：只验绑定，会把一个从没进过账的包放行（包内部自洽与它是否被公布无关）；只验证明确说不出**变的是哪个成员**，篡改过的包与从没入账的包都只回一个 `false`。

实测 4 个伪造件：只验绑定接受 **3/4**，两者合起来拒 **4/4**。

## 叶子

账里的条目提交的是**压缩包字节**，不是 `packet_digest`。摘要覆盖除回执外的每个成员，所以只换回执时摘要不变而包已变；哈希字节则让条目说的就是读者手里那个文件。

## 数字

6 个规模（1、2、3、5、9、17）共 37 个包，每个规模的每个下标都过。4 个伪造件：篡改成员配原证明；邻位包配它自己的证明；同一个包配另一个树头的证明；干脆没有证明。第一个由绑定那一侧抓到并点名成员，其余三个由包含那一侧拒掉。

`log-only` 这 4 个一个都不接受，这是如实的读法：叶子建在压缩包字节上，证明并不比回执更容易伪造。`log-only` 丢的是**诊断**而不是拒的能力——所以函数把 `binding` 与 `inclusion` 分开返回，而不是一个布尔。
