# One case, twice, in two separate corpora

## The gap this closes

#667's `repeat` runs the **full corpus** twice and requires the same verdicts. #668 then
built on it: a stranger needs **one case** to audit one row.

Those two facts do not compose. The single-case path is a *different* path in the
runner: `only=True` copies one package instead of 58, and writes a manifest holding one
row. `repeat` never took it. So until now nothing in this repository said a single-case
run is stable - and if it is not, the per-row audit in #668 reproduces only up to luck.

## What is compared

Each of the 58 cases is run **twice**, in two independent fresh temporary corpora, and
the comparison is over **the whole row the runner emits**, canonicalised
(`json.dumps(sort_keys=True, separators=(",", ":"))`) - not a list of fields I chose to
name. A named-field comparison is only as good as my list; the row is what a stranger
actually reads.

Structural checks, because "twice" is easy to fake:

| check | what it says |
|---|---|
| `dirs:distinct` | the two work directories differ **and** both are gone afterwards |
| `cases:all-answered` | every case run alone answers its own id - a run that answered nothing would satisfy every equality above, vacuously |

## Controls

| control | what it proves |
|---|---|
| `control:verdict-move-seen` | one second-run verdict replaced by another case's is named by `repeat:verdict` |
| `control:note-move-seen` | one row's note given a trailing space is named by `repeat:row-identical` - the row comparison really reads the note field |

## The honest UNKNOWN

**All 58 rows carry an empty note.** `control:note-move-seen` therefore proves the
comparison *reads* the field, but the corpus itself supplies no note text. So
`notes:exercised` is reported as **UNKNOWN**, not PASS:

```
notes:exercised   unknown   0 of 58 rows carry note text; no note-stability claim is made
```

This is the distinction the repository keeps finding missing in other software: *the
check held* versus *the check had nothing to hold*. Reporting the second as a pass is how
a suite ends up green over an unexercised field - and my own first draft of this file did
exactly that, comparing notes that were empty on both sides 58 times.

`READY` here means **nothing failed**. It does not mean every check had something to
check; `summary` and the check list carry the UNKNOWN one, and the document says which.

## Today

```
cases:all-answered             pass      58 of 58 cases answered their own id in both runs
repeat:row-identical           pass      58 of 58 rows byte-identical across two separate runs
repeat:verdict                 pass      58 of 58 verdicts identical
repeat:reasons                 pass      58 of 58 reason sets identical
dirs:distinct                  pass      58 case(s) ran in two distinct directories, both removed
notes:exercised                unknown   0 of 58 rows carry note text
control:verdict-move-seen      pass      case 01 moved INCONCLUSIVE -> PASS; repeat:verdict named it
control:note-move-seen         pass      case 01's note gained one trailing space; the row comparison named it
{"cases": 58, "runs": 2, "verdicts": ["FAIL", "INCONCLUSIVE", "PASS"]}
READY
```

## What this cannot do

- It cannot show the answer is right, only that it is the **same** twice. A deterministically
  wrong runner is stable and this file would pass it.
- Two runs on the same machine, same Python, same second. It does not cover a different
  machine, a different interpreter version, or a different filesystem ordering. #659's
  foreign-runner contract is the place for that.
- It does not cover the note field, as stated above - the corpus has nothing in it.

## 中文

#667 的 `repeat` 把**全语料**跑两次、要求判词相同；#668 由此立论"陌生人核一行只需一例"。这两件事**不自动合成**：单例路径是 runner 里的**另一条分支**——`only=True` 只复制一个包、manifest 只写一行，`repeat` 从来没走它。所以在此之前，本仓没有任何东西说单例跑是稳的；若它不稳，#668 的逐行审计只是"运气范围内"可复现。

这一件：58 例各跑**两次**，在两个各自新建的临时语料里，比较的是 **runner 吐出的整行**（规范化 JSON），不是我挑几个字段名去比——**挑了字段就只比得过我列出的那些**，而陌生人读的是整行。

两条结构检查，因为"跑两次"很容易做假：`dirs:distinct`（两个工作目录不同、且事后都已删除——同一目录跑两次、或留下一个目录，都不是两次）、`cases:all-answered`（每例单独跑都答了自己的 id；一次什么都没答的运行会让上面所有等式真空成立）。

对照：把第二次跑的一例判词改成另一例的，`repeat:verdict` 必须点名；把某行 note 加一个尾空格，整行比较必须点名（证明它真读 note）。

**诚实的 UNKNOWN**：58 行 note **全是空的**。所以那条对照只证明比较**会读**这个字段，语料本身没提供任何 note 文本——`notes:exercised` 报 **UNKNOWN** 而不是 PASS。这正是本仓在别家软件里反复找到的那个区别：**检查成立** vs **检查无事可查**。把后者报成 pass，正是一套测试能在一整片没被检验的字段上变绿的方式——而我这文件的第一版恰好就是那样，空对空比了 58 次。

此处的 `READY` 意思是**没有一条失败**，不是每条都有东西可查；UNKNOWN 那一条在清单里明列，`summary` 也数它。

它做不到的：只证明"两次相同"，不证明答案对（一个稳定地错的 runner 会通过）；只在本机、同一解释器、同一秒内两次，不覆盖换机器/换版本/换文件系统次序（那是 #659 外来 runner 契约的位置）；不覆盖 note 字段（语料里没有）。
