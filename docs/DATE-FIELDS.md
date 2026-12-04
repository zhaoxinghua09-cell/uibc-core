# A field called a date must be a date

## The failure this answers

A sibling project's round 21: `valid_to` was required to be *present* and compared to
`as_of`, but never checked to *be a date*.

```
valid_to "zzz"          -> pass   (sorts after as_of, so "not expired")
valid_to "2026-02-31"   -> pass
valid_to "99999-12-31"  -> pass   (a certificate good for 77,000 years)
audit    valid_to "zzz" -> fail S03   (only because the string sorts before as_of)
```

The last line is the tell: the same unreadable date is "expired" or "valid" depending
on how its first character sorts. No date in that record was ever read.

This repository's date gate (#649) scans **source code** for places that compare
dates as strings. This census asks the other half: among the data the kernels are
actually run against, which fields are called dates and are not ones?

## What is classified

`audit(root)` walks `vectors/**/*.json` - the inputs the kernels are judged on - and
looks at every string under a key whose last underscore-separated token names a time
(`at`, `date`, `iat`, `exp`, `to`, `from`, `until`, `since`, `before`, `after`). That
token rule matters: `mandate` ends in "date" and is not a date; `signedEntryTimestamp`
is a signature.

| class | meaning |
|---|---|
| `calendar` | a plain `YYYY-MM-DD` |
| `instant` | an ISO-8601 instant carrying a zone (`Z`, `+hh:mm`, `-00:00`) |
| `naive` | an instant with **no zone** - not an instant at all: UTC to one tool, local time to another |
| `other` | anything else, including `"zzz"`, `"fixture"`, `"2026-02-31"`, `"99999-12-31"` |

`naive` and `other` are defects unless declared in
`docs/DATE-FIELD-EXCEPTIONS.json`, where each entry carries file, key, exact value and
reason - **and the value must still be in that file**. An exception may not outlive the
thing it excused: a stale excuse fails the `exceptions:grounded` check, naming the file
and key.

## Today

```
fields:dated             pass   200 dated fields: 0 calendar, 199 instant, 1 naive, 0 other
exceptions:grounded      pass   1 exception(s) grounded
control:census-not-blind pass   planted ['zzz','2026-02-31','99999-12-31'] classified ['other','other','other']
{"dated": 200, "exceptions": 1, "of_which_device": {"naive": 1, "other": 0}}
READY
```

200 dated fields in the judged inputs; **199 are real instants; exactly 1 is a naive
instant**, and it is the declared negative control `r05-iat-without-timezone`, whose
whole purpose is to prove the kernel refuses a naive instant instead of reading it as
UTC. `tools/run_authority_quorum.py` reports `rejected=5/5` including it.

The one exception is therefore evidence of a *working* refusal, not a hole. Everything
else that calls itself a date parses.

## What this cannot do

It cannot prove a date is *compared* as a date at every site - that is the source-code
half, #649, and the two halves meet only where both were checked. It also says nothing
about non-string values (`iat` as an integer epoch is legitimate and is counted as
neither defect), or about JSON outside `vectors/`.

## 中文

对手侧第 21 轮：`valid_to` 只被要求**存在**并与 `as_of` 比较，从没被要求**是日期**。于是 `"zzz"` 按字符串排在 `as_of` 之后算"未过期"，`"99999-12-31"` 算"77,000 年后仍有效"；而同一条不可读的日期，判"过期"还是"有效"取决于首字符如何排序。那条记录里没有一个日期被读过。

本仓 #649 是扫**源码**找"把日期当字符串比"的位点。这一件问的是另一半：在内核实际被判的数据里，哪些字段自称日期却不是。

`audit()` 走 `vectors/**/*.json`，看每个键最后一个下划线分段属于时间词（`at`/`date`/`iat`/`exp`/`to`/`from`/`until`/`since`/`before`/`after`）的字符串值。分词规则是有意的：`mandate` 以 "date" 结尾但不是日期，`signedEntryTimestamp` 是签名。

四类：`calendar`（`YYYY-MM-DD`）、`instant`（带时区的 ISO 瞬间）、`naive`（**无时区**的瞬间，根本不是一个瞬间——在一个工具里是 UTC，在另一个里是本地时间）、`other`（`"zzz"`、`"fixture"`、`"2026-02-31"`、`"99999-12-31"` 等）。

`naive` 与 `other` 都是缺陷，除非在 `docs/DATE-FIELD-EXCEPTIONS.json` 里声明；每条例外必须写清文件、键、**确切值**与理由，**且该值仍在该文件里**——例外不许比它所豁免的东西活得更久，过期的豁免会让 `exceptions:grounded` 失败并点出文件与键。

今日：被判输入里 200 个日期字段，199 个是真瞬间，**恰好 1 个是无时区瞬间**，而它是已声明的负控 `r05-iat-without-timezone`——它的全部用途就是证明内核**拒收**无时区瞬间而不是当 UTC 读；`run_authority_quorum` 报 `rejected=5/5`，含它。所以这条例外是一次**有效拒收**的证据，不是漏洞。其余自称日期的都解析得开。

它做不到的：证明每个位点都**按日期比较**（那是源码那一半 #649，两半只在都查过的地方相接）；也不管非字符串值（整数 epoch 合法，既不算缺陷也不计）；也不管 `vectors/` 之外的 JSON。
