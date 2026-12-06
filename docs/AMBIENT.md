# The answer must survive the machine around it

## Why "twice" was the weakest form of "same"

#669 ran each case twice, in two fresh temporary corpora, and got byte-identical rows.
That is worth having, and it is weaker than it looks: the two runs shared the
interpreter's **hash seed**, the console **encoding**, and the **timezone**. A verdict
that leaked any of those would look perfectly stable in that test and change on a
colleague's machine, on CI, or at midnight.

So the runner here is executed as a **child process** with an explicit environment, and
the corpus has to answer the same under seven variants over three axes:

| axis | variants | what a leak would look like |
|---|---|---|
| `PYTHONHASHSEED` | `0`, `1`, `987654321` | a verdict or a reason order derived from set/dict iteration |
| text encoding | `PYTHONUTF8=1` + `PYTHONIOENCODING=utf-8`, and `PYTHONUTF8=0` + `PYTHONIOENCODING=cp1252` | `json.dumps(..., ensure_ascii=False)` printed onto a non-UTF-8 console - the classic Windows/CI break |
| `TZ` | `UTC`, `Asia/Shanghai` | a date judgement that reads the machine's local time instead of the record's zone |

`env:applied` is the check that keeps the other three honest: the child **reports** the
seed and encoding it received, and the report must equal what was set. A matrix that
silently ignores its own variables is one run repeated seven times, and would show seven
green "stable" rows for nothing.

## The control that matters

`control:seed-sensitive-runner-caught` is a three-line synthetic runner whose verdict is
`PASS if hash('alpha') % 2 else 'FAIL'` - i.e. exactly the disease. Run under seed 0 and
seed 1 it must produce different verdicts, or the hash-seed axis is blind. Today it does.

`control:env-not-applied-caught` requires the child's report of its own `tzname` to
differ from a name it was not given; a check that cannot tell "Shanghai" from "UTC" cannot
tell whether `TZ` was passed at all.

## Platform honesty: the timezone axis on Windows

`TZ` is honoured by `localtime()` on POSIX. The Windows C runtime ignores it, so on
Windows the two timezone variants produce **identical** local time, and the axis has
nothing to compare. That is reported as UNKNOWN:

```
answers:stable-tz   unknown   TZ=UTC and TZ=Asia/Shanghai gave identical localtime on this
                              platform; no timezone claim is made
```

On Linux and macOS - where CI runs the suite - the same axis is a real PASS. This is the
`notes:exercised` discipline of #669 applied to a second field: **a check with nothing to
check is named, not credited.** `READY` continues to mean "nothing failed", not "every
check had something to bite".

## Today (Windows)

```
env:applied                          pass      every child saw the seed and io encoding it was given;
                                               TZ did not move localtime here, so no timezone claim is made
answers:same-set                     pass      all 7 variants answered the same 58 case ids
answers:stable-hash-seed             pass      58 of 58 cases identical across 3 hash-seed variants
answers:stable-encoding              pass      58 of 58 cases identical across 2 encoding variants
answers:stable-tz                    unknown   TZ inert on this platform; no timezone claim
control:seed-sensitive-runner-caught pass      a hash()-derived verdict changed between seed 0 and seed 1
control:env-not-applied-caught       pass      the child under TZ=UTC reported tzname ['中国标准时间', '中国夏令时']
{"axes": 3, "cases": 58, "tz_effective": false, "variants": 7, "verdicts": ["FAIL", "INCONCLUSIVE", "PASS"]}
READY
```

Note what the last control printed: under `TZ=UTC` on this machine the child reports
**China Standard Time**. That is not a bug in the test - it is the evidence that Windows
ignores `TZ`, and the reason the axis is UNKNOWN here rather than a fake pass.

## What this cannot do

- It cannot show the answer is **right**, only that seven ambient settings do not move it.
- It does not vary the **interpreter version**, the **OS**, the **filesystem**, or the
  machine. Those belong to the foreign-runner contract (#659), which needs someone else's
  machine, not a child process on mine.
- Seven variants is a matrix, not a proof: it covers the three leaks that are cheap to
  trigger and portable to test. A `LANG`/`LC_ALL` axis was dropped rather than kept as
  decoration - on Windows it changes nothing, and on Linux it duplicates the encoding
  axis.
- On Windows it makes no timezone claim at all, as stated. A reader who needs that claim
  should read the CI log from Linux, not this file.

## 中文

#669 把每例在两个新建语料各跑一次、得到逐字节相同的行。这值得做，但它是"相同"里**最弱**的一种：两次跑共用同一个哈希种子、同一个控制台编码、同一个时区。判词若从这三处漏出，在那次测试里看着完全稳定，而在同事机器上、在 CI 上、或在跨零点时会变。

这一件把 runner 作为**子进程**、带显式环境跑，要求语料在三条轴七个变体下答案相同：`PYTHONHASHSEED`（0/1/987654321，抓 set/dict 迭代序泄漏）、文本编码（UTF-8 对 cp1252，抓 `ensure_ascii=False` 打到非 UTF-8 控制台的经典崩法）、`TZ`（UTC 对 Asia/Shanghai，抓"读本机当地时间而不是记录自带时区"的日期判断）。

`env:applied` 是让另外三条不虚的那一条：子进程**自己报告**收到的种子与编码，必须等于设的值。一个静默忽略自己变量的矩阵，只是同一次跑重复七遍——会给出七行毫无意义的绿。

对照里最重要的是 `control:seed-sensitive-runner-caught`：三行合成 runner，判词为 `PASS if hash('alpha') % 2 else 'FAIL'`，正是那个病。种子 0 与 1 下必须给出不同判词，否则哈希轴是瞎的。今日它确实变了。

**平台诚实**：`TZ` 只在 POSIX 上被 `localtime()` 读；Windows C 运行库忽略它，所以本机两个时区变体给出**相同**本地时间，这条轴无可比之物——报 **UNKNOWN**（"本平台不读 TZ，此处不作时区主张"），而不是 pass。在 CI 的 Linux/macOS 上同一条是真 PASS。这是把 #669 的 `notes:exercised` 纪律用到第二个字段：**无事可查的检查要被点名，不能被记功**。`READY` 仍只表示"没有一条失败"。

顺带一个有意思的读数：本机 `TZ=UTC` 下子进程报告的 `tzname` 是 **'中国标准时间'**——那不是测试的 bug，那正是"Windows 忽略 TZ"的证据，也是这条轴在这里报 UNKNOWN 而不是假绿的原因。

它做不到的：不证明答案**对**，只证明七种环境设定推不动它；不换解释器版本、不换操作系统、不换文件系统、不换机器（那是 #659 外来 runner 契约，需要别人的机器）；七个变体是矩阵不是证明，只覆盖三种便宜且可移植触发的泄漏；`LANG`/`LC_ALL` 轴被**删掉**而不是留作装饰——在 Windows 上它什么都不改，在 Linux 上它与编码轴重复。
