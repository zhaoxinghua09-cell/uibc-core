# Oracle 依据记录对账（Oracle Grounds Reconcile）

**一句话**：`grounds.json` 的每条依据记录都必须唯一连回 `expected.json`，检查 id 必须存在于证据索引，首败检查必须与 expected 一致，依据类别必须落在声明词汇内并与 `uibc_core.basis.BASIS` 保持一致。

## 为什么要有这一件

既有回放测试会把 reject 案例连到 grounds，`test_grounds.py` 也会核对引文段落在 vendored 草案中；但还缺少一条可复用的核心对账轴，用来发现重复依据记录、索引外检查、首败错位、basis 词汇漂移，以及 grounds 与发货 basis 表互相打架。若不做这一层，同一案例可能被两条依据覆盖，或自有选择却引用了草案条款，而目录与总数仍然闭合。

## 检查

| 检查 | 断言 |
|---|---|
| `grounds:cases-unique` | 每个 grounds 案例 id 只出现一次 |
| `grounds:cases-join-expected` | grounds 案例都能连回 expected 案例 |
| `grounds:check-known` | grounds 检查 id 存在于证据索引 |
| `grounds:check-matches-expected` | grounds 检查与 expected 首败检查一致 |
| `grounds:basis-vocabulary` | basis 属于 `draft_mandated` / `borrowed_idea` / `own_choice` |
| `grounds:clause-fields-conditional` | `draft_mandated` 必须带 source、section、quote；其他类别不得携带引文段 |
| `grounds:basis-matches-table` | grounds basis 与 basis 表的 direct/related/none 映射一致 |

## 对照

合成 expected/grounds 上：重复案例、索引外案例、未知检查、检查错位、未知 basis、draft 缺条款字段、非 draft 带引文段、basis 表不一致，均须被点名。

## 它做不到什么

- **不证明 vendored 草案确实包含所引条款**：引文落地校验由 `test_grounds.py` / `check_grounds.py` 负责。
- **不验证包内字节是否真的在该检查处失败**：那是回放 verifier 的职责。
- **不证明外部源文件未被事后改动**：本地引文校验不能替代发布源复核。

## 复现

```bash
python tools/audit_oracle_grounds_reconcile.py       # 七条，末行 READY
python -m pytest tests/test_oracle_grounds_reconcile.py -q
```
