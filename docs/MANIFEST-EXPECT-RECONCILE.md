# 清单接受/拒绝声明对账（Manifest Expect Reconcile）

**一句话**：清单用 `expect`、`expected_checks` 和 `expected_result` 三处重复表达“这例该被接受还是拒绝”。这一件核对三处声明彼此一致，避免 runner 按一侧分支、下游对账按另一侧分类。

## 为什么要有这一件

runner 按 `expect == "accept"` 进入接受分支；行内 `ok` 对账又用“预期检查码为空”判断接受案例。如果清单把接受案例挂上预期码，或把拒绝案例写成空预期码，两侧就会把同一例放到不同阵营；形态检查只确认字段存在、码已声明，看不出这种自相矛盾。

## 三条检查

| 检查 | 断言 |
|---|---|
| `manifest:expect-vocabulary` | `expect` 只能省略（拒绝）或取字面量 `"accept"`；其他值点名到案例 |
| `manifest:expect-agrees-checks` | 接受案例预期检查码必须为空；拒绝案例必须至少登记一个预期检查码 |
| `manifest:expect-agrees-result` | 接受案例 `expected_result` 为 `PASS` / `INCONCLUSIVE`；拒绝案例为 `FAIL` / `INCONCLUSIVE`；不符同时列出案例与两侧值 |

## 对照

合成清单上：把 `01`（接受案例）挂上 `S4`、把 `07`（拒绝案例）清空预期码、把 `01` 标成 `FAIL`、把 `expect` 写成 `maybe`，四类都必须被点名。

## 它做不到什么

- **不证明预期码清单完整**：清单漏登检查码由覆盖线另行负责；本件只核对三处声明不互相打架。
- **不证明判词本身正确**：判词与清单结果的逐例比对由判词对账线负责。
- **不判断案例包内容是否符合清单描述**：案例字节摘要与描述由各自实件负责。

## 复现

```bash
python tools/audit_manifest_expect_reconcile.py              # 三条，末行 READY
python -m pytest tests/test_manifest_expect_reconcile.py -q # 7 passed
```
