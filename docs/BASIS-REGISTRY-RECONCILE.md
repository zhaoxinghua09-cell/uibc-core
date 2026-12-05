# 依据注册表对账（Basis Registry Reconcile）

**一句话**：`uibc_core.basis.BASIS` 的依据登记项必须与 `verify.py` 声明的检查编号双向对齐：注册表不能有陌生检查，声明检查也不能漏挂显式依据登记。

## 为什么要有这一件

既有依据测试会校验未知编号的默认回退、类别和引用形状，但没有显式把注册表键回连到验证器实际声明的检查。一个陌生依据条目可能在给验证器从不发出的检查分类；反之，一个已声明检查也可能静默依赖 `none` 默认回退，而没有显式登记行，同时 grounds 和报告仍看起来一致。

## 检查

| 检查 | 断言 |
|---|---|
| `basis:ids-join-declared` | 每个依据注册表键都能连到已声明检查 |
| `declared:basis-registered` | 每个已声明检查都有显式依据登记项 |

## 对照

合成声明/注册表上：注册表多出陌生编号、声明检查缺少登记项，均须被点名；一致集合必须通过。

## 它做不到什么

- **不判断引用是否准确**：那是规范引用与外部源复核的职责。
- **不判断依据类别是否正确**：本件只做编号双向连接。
- **不验证验证器是否实际走到该检查**：可达性由覆盖与回放测试负责。

## 复现

```bash
python tools/audit_basis_registry_reconcile.py
python -m pytest tests/test_basis_registry_reconcile.py -q
```
