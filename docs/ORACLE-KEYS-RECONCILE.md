# Oracle 密钥登记对账（Oracle Keys Reconcile）

**一句话**：`conformance/oracle/keys.json` 的案例编号必须与 `expected.json` 双向一致；每个登记值必须是 64 位小写十六进制摘要，且不同 oracle 案例不能共用同一个合成密钥。

## 为什么要有这一件

既有回放测试会读取 `keys.json`，按 strict/open 模式把对应合成密钥传给 verifier；但它没有复核登记表与预期表是否双向joined、密钥格式是否漂移，或两个案例是否复用了同一把合成密钥。若不做这一层，可能出现预期案例缺密钥、登记表留下陌生案例、密钥写成大写/截断值，或两个身份共用一把密钥而回放仍只按编号取值。

## 检查

| 检查 | 断言 |
|---|---|
| `keys:cases-match-expected` | expected 与 keys 案例集合双向一致 |
| `keys:hex-shape` | 密钥值为非空 64 位小写十六进制 |
| `keys:unique` | 密钥值在案例间唯一，不被复用 |

## 对照

合成 expected/keys 上：缺登记案例、陌生登记案例、短值/大写/非十六进制值、两个案例共用同一密钥，四类缺陷都必须被点名。

## 它做不到什么

- **不验证密钥与包内封印是否真实对应**：那是回放签名验证线的职责。
- **不判断 open 模式是否应保留密钥登记**：当前登记表为全部案例保留合成密钥，open 模式仅在回放时不传密钥。
- **不证明这些合成密钥保护真实 owner**：它们只是测试诱饵密钥，不是生产身份材料。

## 复现

```bash
python tools/audit_oracle_keys_reconcile.py       # 三条，末行 READY
python -m pytest tests/test_oracle_keys_reconcile.py -q
```
