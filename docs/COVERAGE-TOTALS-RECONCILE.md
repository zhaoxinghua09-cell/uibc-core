# 覆盖表计数算术对账（Coverage Totals Reconcile）

**一句话**：`coverage.json` 的 `totals` 摘要必须从清单案例数、主表行、语料覆盖状态、oracle 案例令牌和 oracle 预期案例数重算一致；`covered + uncovered` 也必须等于 `checks`。

## 为什么要有这一件

既有审计已经核对覆盖表成员集合、runner 发出码、oracle grounds、未覆盖副本和列表卫生。摘要计数仍可能在增删行或改判覆盖状态后留下旧数字：每一行单独看都合理，但顶部 `16/19`、`20 oracle cases`、`30 oracle cases total` 已经和表内事实脱节。此前没有把这些算术字段从来源与主表反推。

## 检查

| 检查 | 断言 |
|---|---|
| `totals:cases-agrees` | `totals.cases` 等于清单案例数 |
| `totals:checks-agrees` | `totals.checks` 等于主表检查行数 |
| `totals:covered-agrees` | `totals.covered` 等于至少挂一个语料案例的行数 |
| `totals:uncovered-agrees` | `totals.uncovered` 等于没有语料案例的行数 |
| `totals:covered-plus-uncovered` | 已发布 `covered + uncovered` 等于已发布 `checks` |
| `totals:oracle-checks-agrees` | `totals.oracle_checks` 等于至少挂一个 oracle 案例的行数 |
| `totals:oracle-cases-agrees` | `totals.oracle_cases` 等于主表 oracle 案例令牌总数 |
| `totals:oracle-cases-total-agrees` | `totals.oracle_cases_total` 等于 oracle `expected.json` 案例数 |

## 对照

合成来源上：已覆盖计数漂移、未覆盖计数漂移、覆盖/未覆盖/检查数不相加、oracle 检查数漂移、oracle 案例令牌数漂移、oracle 预期案例总数漂移，六类都必须被点名。

## 它做不到什么

- **不判断案例是否属于该检查**：成员集合与清单归属由既有覆盖对账模块负责。
- **不验证 oracle 案例是否真的触发该检查**：那是 oracle grounds 与运行回放线的职责。
- **不改变证据分层、见证阈值或负向对照结构**：这些仍属待 owner 拍板的结构性改造。

## 复现

```bash
python tools/audit_coverage_totals_reconcile.py       # 八条，末行 READY
python -m pytest tests/test_coverage_totals_reconcile.py -q
```
