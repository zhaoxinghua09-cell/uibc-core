# 组别语义对账（Group Semantics Reconcile）

**一句话**：`conformance/manifest.json` 里每个案例的 `group`（构建组别）必须与其判定方向一致：基线 `positive` 案例不得声明触发检查、不得期望 FAIL；变异案例必须声明至少一个触发检查、期望 FAIL，且不得标注 `expect: accept`。

## 为什么要有这一件

既有期望审计把 `expect`、`expected_checks`、`expected_result` 三者互相对齐，模式审计又校验了判词词汇；但都没有把 `group` 读回来对照这些字段隐含的方向。一行记录可以被归到变异组别却写着空检查集和通过结果，或被归到 `positive` 却列了触发检查，而期望之间的连接看起来仍然自洽。本件把 `tools/export_conformance.py` 冻结的构建约定显式落成可失败的对账轴。

## 检查

| 检查 | 断言 |
|---|---|
| `groups:vocabulary` | 组别属于固定构建词汇表 |
| `positive:checks-empty` | `positive` 案例不声明触发检查 |
| `positive:result-not-fail` | `positive` 案例不期望 FAIL |
| `mutant:checks-nonempty` | 变异案例至少声明一个触发检查 |
| `mutant:result-fail` | 变异案例期望 FAIL |
| `mutant:not-accept` | 变异案例不标注 `expect: accept` |

## 对照

合成清单上：越界组别、基线带触发检查、基线判 FAIL、变异空检查集、变异非 FAIL、变异标注 accept，均须被点名；一致集合必须通过。

## 它做不到什么

- **不验证变异是否真实**：那是变异体与形式化反证审计的职责。
- **不判断命名检查是否正确**：那是依据注册表与回放审计的职责。
- **不判定运行器实际报告**：那是回放与运行器审计的职责。

## 复现

```bash
python tools/audit_group_semantics_reconcile.py
python -m pytest tests/test_group_semantics_reconcile.py -q
```
