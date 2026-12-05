# 覆盖表未覆盖清单对账（Coverage Uncovered Reconcile）

**一句话**：覆盖主表里没有语料案例的检查项，必须与 `uncovered` 列表、`also_covered_by_oracle` 副本和 `totals.uncovered` 计数逐项一致；标题、oracle 案例集合不能在副本里漂移。

## 为什么要有这一件

既有审计已把覆盖表与清单声明、runner 实际发出码、oracle grounds 分别对账。但覆盖表内部还有三份派生副本：`uncovered` 记录语料未覆盖项及理由，`also_covered_by_oracle` 记录这些项由 oracle 覆盖，`totals.uncovered` 记录数量。此前没有从主表 `checks` 反推这三份副本：一个空案例检查可能漏进未覆盖列表，副本保留旧标题或旧 oracle 案例，总数也可能写成另一个集合，而发出码审计仍可能由其他行看到同一检查码。

## 检查

| 检查 | 断言 |
|---|---|
| `ids:unique` | 主表、未覆盖列表、oracle 副本中的检查 id 不重复 |
| `uncovered:ids-joinable` | `uncovered` 与 `also_covered_by_oracle` 的 id 都能回连主表检查项 |
| `uncovered:set-matches-empty-cases` | 主表 `cases` 为空的检查项集合，必须与 `uncovered` id 集合完全一致 |
| `uncovered:title-agrees` | 未覆盖条目标题与主表标题一致 |
| `uncovered:oracle-cases-agree` | 未覆盖条目 oracle 案例集合与主表 oracle 案例集合一致 |
| `uncovered:reason-present` | 每个未覆盖条目都有非空理由 |
| `also-oracle:matches-uncovered` | oracle 副本的 id 与案例集合与主表未覆盖项一致 |
| `totals:uncovered-agrees` | `totals.uncovered` 与空案例主表数、未覆盖条目数一致 |

## 对照

合成覆盖表上：漏掉一个空案例检查、多挂一个幽灵 id、标题漂移、oracle 案例漂移、oracle 副本漂移、未覆盖总数漂移，六类都必须被点名。

## 它做不到什么

- **不验证 oracle 案例是否真的触发该检查**：那是 oracle grounds 与运行回放线的职责。
- **不判断未覆盖理由是否充分**：本件只核对理由非空，以及标题/案例/计数是否与主表一致。
- **不改变证据分层或见证阈值**：这些仍属待 owner 拍板的结构性改造。

## 复现

```bash
python tools/audit_coverage_uncovered_reconcile.py       # 八条，末行 READY
python -m pytest tests/test_coverage_uncovered_reconcile.py -q
```
