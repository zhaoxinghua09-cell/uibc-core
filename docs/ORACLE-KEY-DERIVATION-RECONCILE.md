# Oracle 密钥派生对账（Oracle Key Derivation Reconcile）

**一句话**：`keys.json` 中每条合成密钥都必须能由固定前缀加案例名复算得到，而不是每轮随机抽取后手工登记。

## 为什么要有这一件

既有 oracle 对账会检查 expected 与 keys 的目录连接、64 位十六进制形状和案例唯一性；但这些检查不能发现“登记值被改成另一把固定密钥”。语料可重建的前提之一，是密钥也遵循生成器里的确定性派生规则。本件把这条规则固化为核心对账轴，防止合成密钥与案例名脱节后，回放仍能按目录闭合。

## 检查

| 检查 | 断言 |
|---|---|
| `keys:cases-registered` | 每个 expected 案例都在 `keys.json` 中有合成密钥 |
| `keys:derived-from-case-name` | 密钥等于 `sha256("uibc-oracle-key/" + case_name)` 的十六进制摘要 |

## 对照

合成 expected/keys 上：缺案例登记、登记密钥被替换为另一把摘要，均须被点名；一致的派生密钥必须通过。

## 它做不到什么

- **不证明包内 seal 与该密钥匹配**：密封与签名校验由回放 verifier 负责。
- **不判断 open 模式是否应携带密钥**：模式与密钥使用规则由回放审计负责。
- **不证明合成密钥保护真实所有者**：这些密钥只用于本地合成夹具。

## 复现

```bash
python tools/audit_oracle_key_derivation_reconcile.py
python -m pytest tests/test_oracle_key_derivation_reconcile.py -q
```
