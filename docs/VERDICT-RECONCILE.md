# 判词逐例对账（Verdict Reconcile）

**一句话**：答案工件形态预检只查判词属于三值，预期码对账只核对预期检查码；这一件按 id 把每行的 `verdict` 与清单该例的 `expected_result` 逐例比对——接受包被标成拒绝、变异包被标成通过，都要点名到具体案例和两边取值。

## 为什么要有这一件

#675 校验了工件形状与计数，#678 核对答案复述的预期码，但没有人把 runner 吐出的判词与清单登记的预期结果对账。runner 可以把一个未改动包判成 `FAIL`，或把一个变异包判成 `PASS`；只要行字段齐全、预期码列表形状正确，前两道门都会放行。清单写了这例应当得到什么结果，答案行的判词必须与之一致。

## 三条检查

| 检查 | 断言 |
|---|---|
| `expected-result:vocabulary` | 清单每个 `expected_result` 都在 `PASS` / `FAIL` / `INCONCLUSIVE` 内；越界值点名 |
| `rows:ids-joinable` | 每个行 id 都能在清单里找到对应案例；陌生人 id 点名 |
| `verdict:matches-manifest` | 逐例相等：行 `verdict` = 清单 `expected_result`；不符案例同时列出清单值与行值 |

## 对照

在合成信封上：把 `01` 的判词改成 `FAIL`（清单为 `INCONCLUSIVE`）、把清单某例结果改成 `MAYBE`、混入一个清单没有的 id，三类都必须被点名。

## 它做不到什么

- **不证明判词本身符合规范**：本件只核对“答案行复述的判词”与“清单登记的预期结果”一致；清单若写错，本件会和清单一起错。
- **不比较发出理由码是否充分**：那是覆盖线与 oracle 线的边界；本件只看判词这一格。
- **不替代冻结答案表**：冻结表核对两次跑之间的稳定复现，本件核对当前答案与清单登记值。

## 复现

```bash
python tools/audit_verdict_reconcile.py              # 三条，末行 READY
python -m pytest tests/test_verdict_reconcile.py -q # 6 passed
```
