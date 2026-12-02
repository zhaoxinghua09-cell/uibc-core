# ccs-conformance-vectors / canonicalization-v1 —— 第三份外来语料

别人家的东西，vendored 进来跑一遍、留读数。不是我们的规范，也不是我们写的代码。

**他们的 `README.md` 是他们的文件，一字未动**（`manifest.json` 里钉着它的 sha256：`bc6077df…`）。我们自己的说明放在这份 `PROVENANCE.md` 里。

## 出处

- 仓库：`github.com/DSHCorrectover/ccs-conformance-vectors` @ `3b6f803`（公开）
- 许可：仓库根 `LICENSE` 是 CC0 1.0（`LICENSE-CC0` 原样保留）；`checkers/` 是 MIT（`LICENSE-checker-MIT` 原样保留）
- 取的范围：**只有 `vectors/canonicalization-v1/`**（2 个案例 / 16 个被 manifest 钉住的文件 / 96K）

## 改了什么

**一个字节没改**。`tools/ccs_canonicalization_crossrun.py` 每次运行都拿他们 `manifest.json` 里的 16 个 sha256 逐一核对磁盘文件；对不上就退 3；另外，磁盘上有、manifest 里没有的文件也报（防止有人往语料里塞东西）。`manifest.json` 自身没法自钉（哈希不能包含自己），这条单独记在读数里。

## 这份语料为什么不一样

前两份是**产品自己的**语料。这一份是专门造来打 RFC 8785 两个经典坑的：整数 `-0` 字面量，以及"数值成员与它的字符串形式"被混淆。每个案例给的不是一句断言，而是：

- `input.json` —— 原始线上字节（UTF-8、无 BOM、一个行尾 LF）
- `canonical.jcs` —— 他们主张的规范字节
- `signature.sig` —— 真签名（64 字节 Ed25519）
- `expected.json` —— 规范字节的 hex/utf8/sha256，**外加非合规实现的预像原文**：`rejected-literal.json`（保留 `-0` 字面量）与 `confusion-*.json`（字符串当数值、两个成员类型对调）
- `negative-signature.sig` —— 对"非合规预像"的真签名

最后这条是这份语料能"诚实跑"的关键：**我们不必自己造一个坏规范化器**去测拒绝，因为他们把坏预像的字节直接发布了。我们要做的只是用自己的 JCS 算规范字节，再核对他们的签名在每个预像上到底是 VALID 还是 INVALID。

## 我们跑出来的（2 案例 / 20 条断言）

| 断言 | negzero | pluszero |
|---|---|---|
| 规范字节 hex / utf8 / sha256 对上 | ✓ | ✓ |
| `canonical.jcs` 文件字节对上 | ✓ | ✓ |
| `input.json` 原始字节 sha256 对上 | ✓ | ✓ |
| 正签名在规范字节上 VALID | ✓ | ✓ |
| 正签名在 rejected-literal 上 INVALID（且预像字节 sha256 对上） | ✓ | ✓ |
| 正签名在每个 confusion 预像上 INVALID（含字节核对） | ✓ ×2 | ✓ ×1 |
| 负签名在 rejected-literal 上 VALID / 在规范字节上 INVALID | ✓ | 该案例没有负签名 |

跨案例控制：两个案例的规范字节不同、签名字节不同（这是一条真断言：签名不是复制的）。

## 没跑的（明写）

这个仓库里还有 `detached-sig-v1`、`mustfail-v1`、`l3-rollback-evidence-v0.1`、`v1.4.0-conformance`（100+ 案例），以及 `checkers/independent_checker.py`（2241 行）。**这些本轮没跑**：前三组考的是他们 CCS 收据协议的语义，不是我们这一层的规范化；`v1.4.0-conformance` 是他们的准入语义，要跑得先实现他们那套字段，那是另一件事。

## 他们自己的检查器（记录，不进 CI）

`checkers/independent_checker.py` 在同一语料上：**81/81 检查通过、2/2 案例**。它要 `jcs` 与 `cryptography` 两个包，不进我们的 CI；读数里记了命令、依赖与结论。

它那 81 条里大部分是**自检**（钉值、文件相等、解析器类型），不是独立证据；我们跑的 20 条是"我们的原语能不能判"。两者不可相加。
