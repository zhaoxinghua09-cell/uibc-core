# Oracle 外部输入对账（Oracle Input Reconcile）

**一句话**：S9 的 `expect_head` 只能挂在 S9 案例上，且必须是 `sha256:` 摘要；S19 的 `state` 只能挂在 S19 案例上，且必须带 subjects、head 摘要与非负整数序列；状态主体必须与包内身份 `agent_id` 一致。

## 为什么要有这一件

S9 是“对外部给定 head 的防回滚”，S19 是“对外部记忆状态的新鲜度判断”；这两类输入不可能由包内自己携带，因此语料把它们随 `expected.json` 一起发出。既有回放测试会读取这些字段并传给 verifier，但没有复核字段是否挂错检查、摘要格式是否漂移、状态主体是否仍对应该包身份。

## 检查

| 检查 | 断言 |
|---|---|
| `s9:expect-head-present` | `expect_head` 只出现在 S9 案例，S9 案例必须携带它 |
| `expect-head:digest-shape` | `expect_head` 为 `sha256:` 加 64 位小写十六进制 |
| `s19:state-present` | `state` 只出现在 S19 案例，S19 案例必须携带它 |
| `state:shape` | state 含 subjects 映射、head 摘要和非负整数 sequence |
| `state:subject-joins-package` | state 主体与包内 `identity.json` 的 `agent_id` 一致 |

## 对照

合成 expected/identity 上：head 挂错检查、S9 缺 head、head 摘要格式错误、state 挂错检查、S19 缺 state、state 缺 head/sequence 或摘要错误、state 主体与身份不一致，均须被点名。

## 它做不到什么

- **不验证 pinned head 或记忆状态是否真的让包在 S9/S19 失败**：那是回放 verifier 的职责。
- **不证明外部 head 来自真实第二方或可信记忆**：这些仍是合成 oracle 的随包输入。
- **不评价状态序列语义是否满足所有新鲜度策略**：策略边界由 freshness 模块与 spec 负责。

## 复现

```bash
python tools/audit_oracle_input_reconcile.py       # 五条，末行 READY
python -m pytest tests/test_oracle_input_reconcile.py -q
```
