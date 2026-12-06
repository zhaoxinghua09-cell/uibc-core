# 决策清单对账（Decision Manifest Reconcile）

**一句话**：`conformance/decisions/manifest.json` 声明的门控案例必须与磁盘上的案例目录、撤销 overlay 和锚点公钥双向对齐；清单不能指向不存在的包或侧车文件，磁盘上的案例目录也不能游离于登记之外。

## 为什么要有这一件

决策层在 `verify()` 之上回答 ALLOW / DENY / HOLD。既有决策向量测试会用清单给我们的门控和两个桩门控打分，但没有把清单声明的路径回连到磁盘：一个声明的包目录或侧车文件可以缺失，一个落盘案例目录可以没有登记行，侧车也可以指向别的案例目录；运行器仍可能只对找得到的东西打分。

## 检查

| 检查 | 断言 |
|---|---|
| `cases:ids-unique` | 决策案例编号唯一 |
| `cases:pkg-directories-exist` | 每个声明的包目录存在 |
| `cases:sidecar-files-exist` | 每个声明的 overlay / anchor 文件存在 |
| `cases:sidecar-belong-to-case` | 每个侧车属于它自己的案例目录 |
| `dirs:manifest-registered` | 每个磁盘案例目录都回连到清单记录 |
| `expect:decision-exit-aligned` | 期望决策与退出码对齐（ALLOW/0、DENY/2、HOLD/3） |

## 对照

合成清单上：重复编号、缺失包目录、缺失侧车、侧车越出本案例、磁盘目录未登记、决策与退出码错配，均须被点名；一致集合必须通过。

## 它做不到什么

- **不重跑门控**：决策是否正确由决策向量运行器与回放测试负责。
- **不判断包字节是否被篡改**：那是 verify 层与签名/ Merkle 检查的职责。
- **不验证撤销签名或目标主体匹配**：那是撤销覆盖层测试的职责。

## 复现

```bash
python tools/audit_decision_manifest_reconcile.py
python -m pytest tests/test_decision_manifest_reconcile.py -q
```
