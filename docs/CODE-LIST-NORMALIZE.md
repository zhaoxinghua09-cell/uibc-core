# 理由码列表规范化对账（Code List Normalize）

**一句话**：预期码与发出码在做集合对账之前，列表本身必须是“非空字符串、无重复”。重复码或空串不改变集合，却会污染摘要、干扰差异比对，日后还可能掩盖真正的缺码。

## 为什么要有这一件

既有对账已经覆盖：预期码是否已声明、行内预期码是否等于清单、发出码是否命中预期、接受案例是否不发拒绝码。这些都按集合比较；一个列表里出现两次同一个 `S4`，或混入空串，集合层面看不出来。本件把列表卫生单独钉住。

## 三条检查

| 检查 | 断言 |
|---|---|
| `manifest:expected-codes-shape` | 清单每例 `expected_checks` 均为非空字符串，且本例内无重复 |
| `rows:expected-codes-shape` | 每行 `expected` 均为非空字符串，且行内无重复 |
| `rows:reported-codes-shape` | 每行 `reported` 均为非空字符串，且行内无重复 |

## 对照

合成清单/信封上：清单 `07` 重复挂 `S4`、行内预期码重复 `S4`、行内发出码重复 `S4`、发出码写成空串，四类都必须被点名。

## 它做不到什么

- **不判断码是否已在 `coverage.json` 声明**：词汇门由 `manifest_schema` / `reason_coverage` 负责。
- **不判断发出码是否命中预期码**：命中关系由 `reported_reconcile` 负责。
- **不重排码序**：本件只查重复与空串，不要求列表按固定顺序输出。

## 复现

```bash
python tools/audit_code_list_normalize.py              # 三条，末行 READY
python -m pytest tests/test_code_list_normalize.py -q # 7 passed
```
