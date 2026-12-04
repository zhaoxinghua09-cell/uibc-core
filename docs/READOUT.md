# A read is a step, not an assumption

## The failure this answers

A step fetches an artefact, the stream stops early, and the step compares the
fragment it got against the hash it expected - calls the difference a fact about
the repository and goes red. Nobody looked at the bytes. On a link where short
reads are routine, that red says *"the inventory is not what the server serves"*
when the truth is *"the download did not finish"*. The opposite failure is worse:
a comparison that treats an unfinished read as agreement and goes green.

Both are the same defect. A read is assumed to have happened, completely, because
it was attempted. In this repository I have hit it twice in one day - a trees
listing that raised `IncompleteRead`, a listing API whose socket read came back
`FileNotFoundError` mid-stream - and both times the first reflex was to treat the
exception as an answer.

## What is built

`uibc_core/readout.py` makes a read a value with three outcomes:

| status | meaning |
|---|---|
| `complete` | the declared length was reached, or no length was declared and the stream ended cleanly |
| `short` | the stream ended before the declared length, or fewer bytes than declared arrived |
| `unread` | the read raised, or the source could not be opened |

`same(a, b)` returns `same`, `differ`, or `unknown`. **`differ` requires both
readouts complete.** A short read and a complete read are `unknown`, with the
reason saying which side was short by how many bytes. So a caller cannot report a
mismatch it did not establish, and the report carries the byte counts instead of
an adjective.

## The audit is not allowed to be blind

`audit(root)` reads every path in `docs/TRACKED-FILES.txt` against the length the
filesystem declares, then re-runs three controls:

1. a stream declaring 100 bytes that ends at 40 must be `short`, and `same` must
   refuse to judge it;
2. two complete reads differing in one byte must be called `differ` - if this
   control stops firing, the audit can no longer say anything and the station
   fails;
3. a stream that raises must be `unread`, and must not be called a difference.

A path the tree simply does not contain is neither short nor unread: it is
**absent**, a fact about packaging (an sdist does not carry every dot-path), and
`absent:noted` names it and counts it instead of letting it pass as agreement.
Today, in the full tree: **2719 tracked paths, 2719 present and read complete,
0 absent, three controls fire, READY.**

## What this cannot do

It cannot tell whether the bytes are the *right* bytes - only whether they
arrived. Content is the hash's job (`docs/PARITY-TABLE.json`,
`docs/OUTSIDER-FILES.txt`), and those now have a prerequisite they did not have
before: a comparison there is only meaningful if its reads completed, and this
module is the place that says so.

It also cannot fix the network. A short read is still a short read; what changes
is that it stops being a verdict.

## 中文

这一页防的是一个很普通的失败：某一步去取工件，流提前断了，这一步拿半截字节和自己期待的摘要比，把差异当成"仓库的事实"，然后变红。没人看过那些字节。在短读本来就常见的链路上，这个红说的是"库存不是服务器给的那样"，而真相是"下载没读完"。反过来更糟：把没读完当成一致，然后变绿。

两者是同一个缺陷——**把"尝试过读"当成"读完了"**。在这台机器上我一天内撞了两次（trees 列表 `IncompleteRead`、列表 API 的 socket 读回 `FileNotFoundError`），两次第一反应都是把异常当成答案。

`uibc_core/readout.py` 把读变成一个带三种结果的值：`complete`（达到声明长度，或未声明长度且干净结束）、`short`（流在声明长度之前结束，或字节少于声明）、`unread`（读抛错，或源头打不开）。`same(a,b)` 返回 `same`/`differ`/`unknown`，**`differ` 要求两边都 `complete`**；一边短一边完整只能是 `unknown`，理由里写明哪一边短了多少字节——调用方再也报不出它没有建立的差异，报告带的是字节数而不是形容词。

`audit()` 对 `docs/TRACKED-FILES.txt` 里每个路径按文件系统声明的长度重读，再跑三条对照：声明 100 字节实读 40 必须判 `short` 且比对拒绝judge；两个完整读差一字节必须判 `differ`（这条不响就说明审计已经瞎了，站点必须失败）；抛错的流必须 `unread` 且不得算差异。树里**没有**的路径既不算短也不算读错，它是**缺席**——打包的事实（sdist 不带点开头目录），由 `absent:noted` 点名并计数，而不许它冒充一致。今日全树：2719 条路径全部存在且读完整，缺席 0，三条对照全响，`READY`。第一版正是在这里被 CI 驳回：sdist 里 275 条点路径不存在，被当成"读不完整"，那是把打包事实说成读取缺陷。

它做不到的是判断字节**对不对**——那只能判断到没到。内容归摘要管（`docs/PARITY-TABLE.json`、`docs/OUTSIDER-FILES.txt`），而它们现在多了一个以前没有的前提：那里的比对只有在其读取完整时才有意义，这个模块就是说出这句话的地方。它也修不了网络：短读依旧是短读，改变的只是它不再是一个判词。
