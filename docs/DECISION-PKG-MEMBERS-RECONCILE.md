# 决策包必备成员对账（Decision Pkg Members Reconcile）

**一句话**：决策清单每个案例的包目录 `pkg` 必须携带完整成员——身份记录、生命周期日志、包清单、证据索引、密封件；这是在目录存在、侧车归属、决策/退出码对齐之外，把包目录结构完整性也钉住。

## 为什么要有这一件

决策清单审计已把声明的包目录对回磁盘并确认目录存在，但没有核对目录内是否真有密封包应有的成员：一个包目录可以是空的，或缺身份记录、生命周期日志、包清单、证据索引或密封件，而目录存在、侧车归属、决策/退出码配对检查仍然全部通过。本件在决策侧补上目录成员完整性核对，与语料侧案例树成员思路平行。

## 检查

| 检查 | 断言 |
|---|---|
| `pkg:members-present` | 每个决策包目录含 `identity.json`、`lifecycle.json`、`manifest.json`、`evidence/index.json`、`signatures/seal.json` |

## 对照

合成套件上：缺成员的包、空目录，均须被点名；成员齐全的一致集合必须通过。

## 它做不到什么

- **不重算任何摘要或核验密封件有效性**：那是摘要与密封审计的职责。
- **不重跑门禁或判断决策是否符合策略**：那是决策向量运行器与回放审计的职责。
- **不判定运行器实际报告**：那是回放与运行器审计的职责。

## 复现

```bash
python tools/audit_decision_pkg_members_reconcile.py
python -m pytest tests/test_decision_pkg_members_reconcile.py -q
```
