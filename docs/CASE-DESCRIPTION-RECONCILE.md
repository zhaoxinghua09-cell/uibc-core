# 案例描述对账（Case Description Reconcile）

**一句话**：清单形态门只检查案例字段存在，答案形态门只检查行字段齐全；这一件逐例核对清单 `attack` / `why` / `expectation` 非空，且答案行内 `attack` 与清单同名案例的描述一致。

## 为什么要有这一件

`attack` 是报告读者最先看到的场景描述，`why` / `expectation` 说明为什么该案例被拒绝或接受。此前这些字段即使留空、或答案行复制成另一段描述，形状检查也可能通过。报告就会把一个与注册案例不一致的描述挂在某个 id 下。

## 三条检查

| 检查 | 断言 |
|---|---|
| `manifest:description-fields` | 每个案例的 `attack`、`why`、`expectation` 去除空白后非空；缺失字段点名到案例 |
| `rows:ids-joinable` | 每个答案行 id 都能在清单中找到；陌生人 id 被点名 |
| `rows:attack-matches-manifest` | 行内 `attack` 与清单同名案例的 `attack` 完全一致；不符案例同时列出清单值与行值 |

## 对照

在合成信封/清单上：把某案例 `why` 改成空白、把 `01` 行的 `attack` 改成另一段描述、追加一个清单不存在的 `zz` 行，三类都必须被点名。

## 它做不到什么

- **不证明描述准确刻画了包内容**：本件只核对非空与同名字段一致；描述是否对应实际攻击形态，属于覆盖/oracle 线。
- **不核对 `note` 文本**：行内说明字段由答案形态与语料覆盖线另行处理。
- **不重新判断判词或理由码**：判词、拒绝标志、发出理由码分别由各自对账线负责。

## 复现

```bash
python tools/audit_case_description_reconcile.py              # 三条，末行 READY
python -m pytest tests/test_case_description_reconcile.py -q # 6 passed
```
