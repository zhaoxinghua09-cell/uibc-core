# The unified social credit identifier: what a check can prove

GB 32100-2015 *法人和其他组织统一社会信用代码编码规则* defines the 18-character
code every registered organisation in China is assigned. It is a **registration
number**, not a DID method and not a personal identifier — though a sole
trader's code is tied to a named person, which is why this module logs nothing.

Until this round the repository had nothing for it: `docs/` did not mention
`32100` and no module could reject a code with a wrong check character. "We read
national identity codes" therefore did not extend to the country's *organisation*
identifier, which is the one that appears on invoices, contracts and licence
plates.

## What is implemented

`uibc_core/credit_code_cn.py`, checked by `tests/test_credit_code_cn.py`
(21 cases).

| clause | rule | what the module does |
|---|---|---|
| 4.1 | 18 characters; five parts: authority 1, category 1, division 6, subject 9, check 1; character set is digits and A-Z **without I, O, Z, S, V** | length, per-character membership, and the excluded letter is named together with why it is excluded |
| 4.2.1 | position 1 in table 2: `1` 机构编制, `5` 民政, `9` 工商, `Y` 其他 | refuses anything else |
| 4.2.2 | position 2 in table 3: `1`, `2`, `3`, `9` | refuses anything else **for the three named authorities**; the pair is not asserted (see below) |
| 4.2.3 | positions 3-8 per GB/T 2260, digits only | digits checked; province prefix (positions 3-4) checked against the 34 carried codes plus `91`; district table absent |
| 4.2.4 | positions 9-17 are an organisation code per GB 11714 | membership in the character set only; **GB 11714's own check is not implemented** and `detail` says so |
| 4.2.5 | ISO 7064-style MOD 31-3: `W_i = 3^(i-1) mod 31`, `C18 = 31 - (Σ C_i W_i mod 31)`, `31 → 0`, `30 → Y` | recomputes the check character; a mismatch reports both the character found and the character the arithmetic gives |

Annex A's value table is carried as `CHARSET`, whose index *is* the value — the
31 characters are the digits and the letters without I, O, Z, S, V, which is
also why `Y` is 30 and not 34.

## Two things the standard prints, used as pins

* **Annex B's worked example.** `91350100M000100Y4` gives per-position products
  9, 3, 27, 135, 0, 26, 0, 0, 420, 0, 0, 0, 8, 0, 0, 900, 112; the sum is 1640,
  `1640 mod 31 = 28`, and `31 - 28 = 3`. The test recomputes that sum from
  tables transcribed by hand, not from the module, and then asserts the module
  says the same thing: `91350100M000100Y43`.
* **The two special cases.** `31 - remainder` can land on 31 or 30, which the
  standard writes as `0` and `Y`. Both are exercised by codes the arithmetic
  constructs (`…M00010022` → `0`, `…M00010012` → `Y`), labelled in the tests as
  constructed rather than collected: **no registry was queried, and none of these
  strings is presented as an issued code.**

## The ceiling

A consistent credit identifier comes back **`INCONCLUSIVE`**, never `VERIFIED`, and
there is no branch in the module that produces `VERIFIED` — a test reads the
source and fails if the word appears.

The reason is the same as for GB 11643: the check character is internal
redundancy. It can prove a string *wrong*; it cannot prove the code was *issued*.
Allocation is the registrar's act, the standard defines no registry a verifier
may query, and the code carries no signature and no issuer field.

`INVALID` is kept for what contradicts: a character outside the set, a length
that is not 18, an authority or category outside the standard's tables, a
division prefix that is not a province, an all-zero subject identifier, or a
check character the arithmetic does not give.

## What is deliberately not claimed

* **The nine-character subject identifier is not verified.** GB 11714 defines its
  own check character and this build does not implement it. The `detail` string
  and `SPEC["not_checked"]` both say so; the alternative — quietly implying "the
  nine characters are fine" — is the kind of statement this repository refuses.
* **The authority-to-category pair is not asserted.** The accessible copy of
  table 3 is garbled where 工商's rows are printed, and every named authority uses
  the same four values, so asserting the pair would add a rule the text does not
  clearly support.
* **Positions 3-8 below province level are not checked.** GB/T 2260's district
  table is not in hand and is not invented.
* **Nothing here says an organisation exists.** `authority()` and `division()`
  report what the standard's words are; they do not look anything up.

## Sources

* GB 32100-2015, full text as published by 全国组织机构统一社会信用代码数据服务中心,
  mirrored at 山丹县人民政府:
  `https://www.shandan.gov.cn/zfxxgk/fdzdgknr/qtfdxx/shzz/202402/W020240220405892314500.pdf`
  (clause 4.1-4.2.5, table 2, table 3, table 4, annex A, annex B).
* 国家市场监督管理总局 announcement page for the standard:
  `https://www.samr.gov.cn/djzcj/zyfb/zjfb/art/2023/art_a8d1b8170ccc4f699f07d5cb6d19b591.html`
* 南昌县人民政府 reprint of the same clauses (used as a second copy for the
  weights table and the `Y`/`0` special cases):
  `https://ncx.nc.gov.cn/ncxrmzf/zdfa/202404/57b8a5d47a7e43019f2ac2efb118841a.shtml`
* GB/T 2260 (administrative division codes), GB 11714 (organisation codes) —
  named as the standards the clauses delegate to; the second is not implemented
  and the first only at province level.
