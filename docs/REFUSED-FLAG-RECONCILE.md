# 行内 `refused` 与判词对账（Refused Flag Reconcile）

**一句话**：答案工件只检查行字段齐全，判词对账只核对判词与清单预期；这一件逐行核对行内 `refused` 布尔是否与本行 `verdict` 一致——`FAIL` 必须为真，`PASS` / `INCONCLUSIVE` 必须为假。

## 为什么要有这一件

`refused` 是下游最容易直接读取的拒绝标志。如果它与本行判词脱节，一个通过案例会被记成拒绝，一个拒绝案例会被记成通过；摘要计数若另算，还可能与行内标志各说各话。此前没有人逐行核对这两个字段。

## 两条检查

| 检查 | 断言 |
|---|---|
| `row:refused-boolean` | 每行 `refused` 必须是布尔；非布尔值点名到案例 |
| `row:refused-agrees-verdict` | `FAIL` 行 `refused=true`；非 `FAIL` 行 `refused=false`；不符案例列出判词与标志值 |

## 对照

在合成信封上：把 `01`（`INCONCLUSIVE`）标成 `refused=true`、把 `07`（`FAIL`）标成 `refused=false`、把某行 `refused` 写成字符串 `yes`，三类都必须被点名。

## 它做不到什么

- **不证明判词本身正确**：本件只要求行内两个字段自洽；判词对不对由判词/清单对账线负责。
- **不核对信封级 `refused` 计数**：整体计数与 FAIL 行数的关系由答案形态门负责。
- **不比较理由码或理由文本**：本件只看布尔标志与判词。

## 复现

```bash
python tools/audit_refused_flag_reconcile.py              # 两条，末行 READY
python -m pytest tests/test_refused_flag_reconcile.py -q # 6 passed
```
