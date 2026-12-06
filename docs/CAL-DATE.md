# Dates that are dates

Muse's UC30 probe #293 stopped adding metrics and looked for a defect instead.
It found two in one family, and both were the same mistake wearing different
clothes: **a date compared without being read as a date.**

- `judge_closure` ordered four step dates as strings, so `"aaa" < "bbb" < "ccc"
  < "ddd"` passed the flow check, and so did `2026-02-31`.
- `_days_between` swallowed `ValueError` and returned `0`, so every unreadable
  report date became "on time" against a 15-day window.

Two fixes close those two holes. Neither closes the family. `cal_date.py` is the
gate, and `probe_string_order_sites()` is the thing that says where the next one
would go.

## The gate

A calendar date is ten characters, ASCII digits around two dashes, accepted by
`datetime.date.fromisoformat`, and nothing else:

| input | refused because |
|---|---|
| `aaa`, `jan`, `month` | not the shape |
| `2026-04-04x` | eleven characters |
| `2026-02-31` | February has 28 days in 2026 |
| `2026-3-4` | the shape is fixed-width |
| `99999-04-04` | five-digit year |
| `２０２６-０４-０４` | full-width digits are not ASCII |
| `" 2026-04-04"` | the value is accepted or refused; it is not trimmed into shape |

And `days_between()` raises rather than returning 0. "The report is late" and
"the report date could not be read" are different facts; a 0 says the first
one, and the caller has to prove both inputs before asking. The exception is a
bug in the caller, not a plausible input.

## What the comparison was hiding

Two wrong judges, measured rather than described, over five four-step chronologies:

```
judge string-order accepts 4/5 chronologies, cal-date accepts 1
deadline lenient reads 3/4 as on-time; strict decides 1, refuses 2
```

Four out of five: only the all-real-dates chronology should pass, and the
lettered one, the month-name one, the `2026-04-04x` one and the `2026-02-31`
one all did. The deadline side reads three of four as on time - the two
unreadable cases and the one genuinely within the window - because a swallowed
error cannot tell them apart.

## The probe, on our own tree

`python tools/probe_cal_dates.py` scans every module under `uibc_core/` for a
comparison whose operand reads a date-shaped field with no parse on the line,
excluding type hints, `->` arrows and byte unpacking.

```
probe scanned 61 modules, named 4 string-ordered date sites, 4 behind a strict reader
```

All four are `revocation_delta.py` and `revocation_list.py`, comparing
`issued_at` and `revoked_at`. All four are **justified**: both fields are
produced by `_read_time()`, which insists on exactly `YYYY-MM-DDTHH:MM:SSZ` and
then runs `strptime`, so an unparsed value never reaches the comparison. That is
the difference between our tree and the code #293 found - not that we compare
dates as strings, but that the strings in hand are already proven to be dates.

The probe is deliberately a candidate finder and not a verdict: a normalized
date compares fine as a string, and a probe that claimed otherwise would be
wrong on its own repository. What it buys is that the next date field added
somewhere without a reader shows up in a count a person reads, instead of
waiting for a probe to find it the way this one was found.

---

# 是日期的日期

Muse 的 UC30 探针 #293 这一轮没有继续加指标，而是去找缺陷。它在同一族里找到两个，两者是同一个错误的两种穿法：**日期没被当作日期读出来就参与比较。**

- `judge_closure` 把四个步骤日期按字符串排序，于是 `"aaa" < "bbb" < "ccc" < "ddd"` 通过了流程检查，`2026-02-31` 也通过了。
- `_days_between` 吞掉 `ValueError` 返回 `0`，于是每个读不出的报告日期都变成 15 天窗口内的「按时」。

两处修完只堵两个洞，堵不住这一族。`cal_date.py` 是那道门，`probe_string_order_sites()` 是指出下一个洞会长在哪里的东西。

## 门

日历日期是十个字符、两个破折号夹着 ASCII 数字、能被 `datetime.date.fromisoformat` 接受，此外一律不算。`days_between()` 读不出就抛错，不返回 0——「报告迟了」和「报告日期读不出」是两件事，返回 0 是在说第一件。

## 比较藏住了什么

两个错判器，是量出来的，不是描述的：字符串排序判器接受 5 种四步编年史里的 4 种，只有全是真日期的那种该过。期限一侧把 4 种里的 3 种读成按时。

## 对我们自己的树跑探针

扫 `uibc_core/` 下全部 61 个模块，点名 4 处按字符串比较的日期位点，全部在 `revocation_delta.py` 与 `revocation_list.py`，比较 `issued_at` 与 `revoked_at`。四处都**站得住**：两个字段都由 `_read_time()` 产出，它要求严格的 `YYYY-MM-DDTHH:MM:SSZ` 再过 `strptime`，没被解析过的值进不了比较。这正是我们这棵树和 #293 那处代码的区别——不是我们不按字符串比日期，而是手上的字符串已被证明是日期。

探针刻意只做候选发现、不下判决：规范化后的日期按字符串比完全正确，一个宣称相反的探针在自己仓里就是错的。它买到的是：下一个没配读取器就加进来的日期字段，会出现在一个人会读的计数里，而不是等下一次探针像这次一样把它找出来。
