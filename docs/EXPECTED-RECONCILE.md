# 预期检查码逐例对账（Expected Reconcile）

**一句话**：答案工件形态预检只查 `expected` 是个列表，没拿它和清单对账；这一件按 id 把每行的 `expected` 与清单该例的 `expected_checks` 逐例比集合——缺一个预期码、多一个预期码都要点名到具体案例。

## 为什么要有这一件

#675 校验了工件的形状与计数，但 `expected` 列表只被确认是列表。runner 可以给某例吐出错误的预期检查码，形态检查照样通过。清单写了这例该被哪些码拒绝，答案里复述的预期码必须与之一致；否则下游对照"预期 vs 实际"时，比的是一份可能写错的预期。

## 两条检查

| 检查 | 断言 |
|---|---|
| `rows:ids-joinable` | 每个行 id 都能在清单里找到对应案例；陌生人 id 点名 |
| `expected:matches-manifest` | 逐例集合相等：行 `expected` = 清单 `expected_checks`；缺码、多码分别按案例点名 |

## 对照

在合成信封上：某例丢掉一个预期码（`07` 丢 `S4`）、某例多加一个陌生码（`S77`）、混入一个清单没有的 id，三类都必须被点名。

## 它做不到什么

- **不判断实际发出码对不对**：`reported` 与 `expected` 的对照是 oracle 线的事；本件只核对"答案复述的预期"与"清单登记的预期"一致。
- **不校验预期码是否已声明**：那是清单形态线（#674）与覆盖线（#672）的边界。
- **集合比较，不比顺序**：预期码顺序在本语料内不具语义；若未来顺序有意义，需另立检查。

## 复现

```bash
python tools/audit_expected_reconcile.py        # 两条，末行 READY
python -m pytest tests/test_expected_reconcile.py -q   # 6 passed
```
