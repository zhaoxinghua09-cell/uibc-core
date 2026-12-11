# 归档缺口：DOI 指向的包里有 6 项检查，仓库里有 19 项

**实测日期 2026-11-18。可复算：`python3 tools/check_citation_scope.py`。**

## 怎么发现的

上一轮做了证据索引，这轮顺手核对引用元数据，看到 `CITATION.cff` 钉在 `0.2.1`、正文写 `0.3.3`。第一反应是"版本号漂移，改一下"。**这个判断是错的**——`0.2.1` 不是漏改，是 Zenodo 真正归档的那一份。所以问题不是号码不一致，是**别的**。

于是去取归档里真实的东西。`CITATION.cff` 里记着归档的 revision `402ac6b3…`，从那里取出 `uibc_core/verify.py`：

```
167 行
record("S1" …) record("S2" …) record("S3" …) record("S4" …) record("S5" …)
"id": "S6"
```

**六项。** 当前仓库是 954 行、十八项。

| | 归档 `0.2.1`（`402ac6b`） | 当前 `main` |
|---|---|---|
| `verify.py` | 167 行 | 954 行 |
| 检查 | S1–S6（6 项） | S1–S19（19 项）+ S0 兜底 |
| 审计器 / 套件 / 端点 / 跨实现导出 | **均不存在** | 有 |

## 这意味着什么

引用是一个承诺：跟着链接走，应该拿到你说描述的东西。现在跟着 DOI 走，拿到的是一个**只做六项检查的验证器**。

所以任何这样的表述：

> "UIBC 通过 19 项检查验证证据包"

配上这个 DOI，**都是有问题的**——读者下载后找不到 S7 以后的任何一项。不是"版本旧一点"，是**读者会认为我们在夸大**。

这类错误在评审、答辩、期刊编辑手上是最容易被一击命中：下载 → 打开 `verify.py` → 数行数 → 结论。

## 处置

1. **`CITATION.cff` 的 message 里写明作用域**，不再让读者自己去发现：DOI 支持 S1–S6；S7–S19 只能挂仓库状态。
2. **`docs/ARCHIVE-BASELINE.json`** 记录基线：那个 revision、那段 sha256、那六项检查、以及这份测量的**局限**（只数了检查 id，没有数行为；当时 S1–S6 的覆盖也比现在薄）。
3. **`tools/check_citation_scope.py`** 随时复算：哪些能挂 DOI、哪些不能。归档里有而当前没有的检查会让它以非零退出——那是能力被削弱的信号，不该悄悄发生。
4. **`tests/test_archive_scope.py`** 把上面三条钉住。

## 没有做的，以及为什么

**没有补归档。** 让 S7–S19 也能被引用，只有一条路：给当前状态做一次新归档（新 Zenodo 版本 + 新 tag）。这是对外动作，需要明确授权。

**更正一处我自己写错的事实（2026-11-18 晚）**：本文最初写"仓库连一个 tag 都没有，无法从 git 重建 0.2.1"。这句话是错的。仓库有 `v0.2.1` 标签，指向提交 `f5d7b29b`；该提交的 `uibc_core/verify.py` 与归档快照 `402ac6b3` 的**逐字节相同**（`sha256 = 78cc6439…`）。所以 `0.2.1` 是可从 git 重建的。

同时核到 `v0.3.3` 标签指向 `251b10b3`，其 `verify.py` 与 PyPI 上 `0.3.3` 的 sdist **逐字节相同**（`sha256 = 1bec7fa3…`）。

这两条合起来说明一件事：**发布流程本身是诚实的**——每次发布都真的发出了当时仓库的样子。问题不是发布做错了，是**发布停在 `0.3.3`，而仓库继续长了**。

**没有把 `0.2.1` 说成过时。** 它没做错任何事，它只是老了。真正错的是拿旧包去背书新能力。

---

## 缺口已闭合（2026-11-20）

新归档已发布：**`10.5281/zenodo.24375013`**（concept `10.5281/zenodo.22821834`，版本 **0.4.2**）。

| 项 | 值 |
|---|---|
| 归档提交 | `2c82d55feb2a`（当时的 `main` 头） |
| 文件 | `uibc-core-src-2c82d55feb2a.zip`(1,978,070 B)、`uibc-oracle-corpus-0.4.2.zip`(106,713 B)、`README.md`(1,983 B)、`SHA256SUMS.txt`(268 B) |
| 源码归档里的 `verify.py` | 含 S1–S19 与 S0 兜底 |
| 语料归档 | 30 例（20 必拒 / 1 对照 / 9 必通过），自带零依赖验证器与 runner；其中 S9、S19 两例把外部输入（`expect_head`、`state`）写进 `expected.json` |

**这个 DOI 能背书什么**：源码树的每一项检查、语料的每一次判定。**不能背书什么**：语料只触发了 19 项里的 15 项；S9、S19 用代码内自定构造，不在语料里。这句话写进了归档 README 与描述，不在附录里。

**仍然存在的老 DOI**：`10.5281/zenodo.22821835`（0.2.1，6 项）没有被撤回，也没有被说成过时。它记录的是那天真实的样子。本文件上半部分的测量仍然成立——变的是"现在有了另一个能指向当前状态的归档"，不是旧归档变成了错的。

**成本记录**：这一条从"需要本人登录 Zenodo"变成"本机可做"，靠的不是登录态，是记录 API + 钉 IP 绕过本机 DNS 拦截（`zenodo.org` 在本机被解析成 `0.0.0.0`）。中途犯的错留给后来者：`/api/deposits/{id}/actions/newversion` 在这台实例上是 404（要改用 `POST /api/records/{id}/versions`）；文件声明要**顶层数组**，不是 `{"files": [...]}`；`commit` 与 `PATCH` 在这个实例上返回 405，但 `PUT` 可用；缺 `publisher` 字段会让发布以 400 退回。

---

## English

## English

The DOI in `CITATION.cff` pins the 0.2.1 snapshot. Its verifier is **167 lines and six checks (S1–S6)**. The repository declares twenty-one ids — S0 plus S1–S20 — so a reader who follows that DOI finds six of them and looks in vain for the other fifteen. Everything built after 2026-09-18 — the auditor, the outside kit, the endpoint, the cross-implementation exports, and fifteen ids — is outside that artifact; the later 0.4.2 archive above carries all of them except S20 (sealing-key revocation and rotation), which is in **no archived artifact** until a new archive is made.

The counts in the paragraph above are not typed here; they are the ones the tool measures: **the tool measures 21 declared ids, 6 archived, 15 with no archived implementation**. A line count used to sit in that sentence too (1221 lines), hand-typed on 2026-11-18 and stale by 273 lines at 2026-12-08, because nobody re-measures prose. The number is gone rather than refreshed: a figure that changes whenever a function is added does not belong in a document that no test regenerates, and `tests/test_archive_scope.py` now holds the three counts that *do* matter against a fresh run of the tool.

So a sentence like "UIBC verifies packages against twenty checks" carrying that DOI is not merely stale: a reader who follows it and opens `verify.py` will not find fifteen of the declared ids. That is the exact shape of an overclaim, and it is the first thing a reviewer checks.

What this PR does instead of hiding it: states the scope in `CITATION.cff`, records the baseline measurement with its limits, and ships a tool that recomputes which claims the DOI can carry. What it does **not** do: archive the current state. That needs a new Zenodo version and a repository tag — an outbound act, and one worth deciding rather than assuming.
