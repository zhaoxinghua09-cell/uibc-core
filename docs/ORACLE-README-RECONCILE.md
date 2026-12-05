# Oracle 说明文本对账（Oracle Readme Reconcile）

**一句话**：`conformance/oracle/README.md` 里写给陌生复核者的案例数与 `kind` 词汇，必须和 `expected.json` 的实际语料保持一致。

## 为什么要有这一件

既有 oracle 对账逐条连接 expected、keys、grounds、外部输入和 basis 记录；行级目录仍然闭合时，README 散文仍可能滞后：案例数变了而说明没改，或新增一种 `kind` 却只写在生成器和数据里。本件把 README 当成一份需要被复核的来源文本，避免目录与机器字段都正确、面向人的说明却已经漂移。

## 检查

| 检查 | 断言 |
|---|---|
| `readme:cases-count-accurate` | README 开头声明的案例数等于 expected 案例数 |
| `readme:kinds-documented` | expected 中出现的每个 `kind` 都在 README 词汇中被说明 |

## 对照

合成 expected/README 上：案例数写错、README 缺少案例数、漏掉某个 kind 词汇，均须被点名。

## 它做不到什么

- **不逐条复核 README 中所有语义说明**：本件只对账案例数和 kind 词汇。
- **不证明 README 的重建命令能逐字节复现语料**：可重建性由 oracle 可复现测试负责。
- **不替代 verifier 语义判定**：包是否真的走到声明检查，仍由回放 verifier 负责。

## 复现

```bash
python tools/audit_oracle_readme_reconcile.py
python -m pytest tests/test_oracle_readme_reconcile.py -q
```
