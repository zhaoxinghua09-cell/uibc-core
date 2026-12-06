# Oracle 阵营词汇对账（Oracle Vocabulary Reconcile）

**一句话**：`expected.json` 的 `kind` 只能是 `accept` / `reject` / `reject-or-accept`，`mode` 只能是 `strict` / `open`，`expected_verdict` 只能是 `PASS` / `FAIL`；阵营标签还必须与判词和首败字段一致。

## 为什么要有这一件

既有审计已经把判词、首败检查和 grounds 连到覆盖表与索引，但没有复核案例使用的阵营词汇本身是否漂移，也没有检查 accept/reject 标签是否和 PASS/FAIL、首败字段互相矛盾。若不做这一层，可能出现未知 mode、把 accept 写成 FAIL、或 reject 案例不带首败，而总数与目录仍然闭合。

## 检查

| 检查 | 断言 |
|---|---|
| `kind:vocabulary` | kind 属于 `accept` / `reject` / `reject-or-accept` |
| `mode:vocabulary` | mode 属于 `strict` / `open` |
| `verdict:vocabulary` | verdict 属于 `PASS` / `FAIL` |
| `kind:verdict-alignment` | accept 必须 PASS 且无首败；reject 必须 FAIL 且有首败；flexible 必须与首败字段一致 |
| `verdict:fail-field-consistency` | PASS 不带首败，FAIL 必须带首败 |

## 对照

合成 expected 上：未知 kind、未知 mode、未知 verdict、accept 被写成 FAIL、reject 被写成 PASS、PASS 带首败或 FAIL 缺首败，均须被点名。

## 它做不到什么

- **不验证包内字节是否真的产生该判词**：那是回放 verifier 的职责。
- **不判断 strict/open 模式下封印行为是否符合所有实现语义**：模式语义由 verify 与 spec 负责。
- **不证明 reject-or-accept 案例覆盖了所有可接受/可拒绝边界**：那是语料设计充分性问题。

## 复现

```bash
python tools/audit_oracle_vocab_reconcile.py       # 五条，末行 READY
python -m pytest tests/test_oracle_vocab_reconcile.py -q
```
