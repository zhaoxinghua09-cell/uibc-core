# 覆盖表与清单对账（Coverage Manifest Reconcile）

**一句话**：`coverage.json` 里每个检查项名下的案例集合，必须与 `manifest.json` 中 `expected_checks` 的声明逐码一致；不能保留清单已移除的案例，也不能漏掉清单声明的案例。

## 为什么要有这一件

既有覆盖审计已经分别核对：覆盖表与 runner 实际发出的理由码、覆盖表与 oracle grounds、以及覆盖表的汇总算术。但覆盖表的“清单来源”方向此前没有重算：清单把某案例从某个检查项移走后，覆盖表仍可能挂着旧案例；反之清单新增期望后，覆盖表也可能漏挂。运行结果若由另一案例发出同一码，发出码审计未必能暴露这种来源表漂移。

## 三条检查

| 检查 | 断言 |
|---|---|
| `table:cases-joinable` | 覆盖表出现的每个案例 id 都能在清单中找到 |
| `table:cases-match-manifest` | 每个检查项的覆盖案例集合，恰好等于清单中 `expected_checks` 声明该码的案例集合；缺失与多出分别点名 |
| `totals:cases-agrees` | 覆盖表 `totals.cases` 与清单案例总数一致 |

## 对照

合成清单/覆盖表上：覆盖表挂入陌生案例 `99`、从 `S4` 移除清单声明的 `07`、给 `S2` 多出清单未声明的 `07`、案例总数多算一例，四类都必须被点名。

## 它做不到什么

- **不验证验证器是否真的发出该码**：实际发出情况由 `reason_coverage` 与 runner 线负责。
- **不核对 oracle 案例**：oracle 侧由 `coverage_audit` 对 `grounds.json` 对账。
- **不新增或修订检查词汇**：本件只在既有清单与既有覆盖表之间做集合对账。

## 复现

```bash
python tools/audit_coverage_manifest_reconcile.py                # 三条，末行 READY
python -m pytest tests/test_coverage_manifest_reconcile.py -q     # 7 passed
```
