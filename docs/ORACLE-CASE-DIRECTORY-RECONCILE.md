# Oracle 案例目录对账（Oracle Case Directory Reconcile）

**一句话**：`conformance/oracle/expected.json` 的登记案例必须与 `conformance/oracle/cases/` 下的目录双向对齐：登记项要有目录，目录也要有登记项。

## 为什么要有这一件

既有 expected 对账只检查“已登记案例是否存在目录”，没有反向检查“目录是否都被登记”。一个遗留合成包目录可以留在密封语料旁边而不被回放判定，同时登记表、grounds 和覆盖表仍各自自洽。本件把注册表与磁盘目录之间的双向连接补齐。

## 检查

| 检查 | 断言 |
|---|---|
| `cases:ids-unique` | expected 案例编号不重复 |
| `cases:expected-join-directories` | 每个登记案例都有对应目录 |
| `dirs:expected-joined` | 每个目录都能回连到 expected 登记项 |

## 对照

合成登记表/目录上：登记项缺目录、目录缺登记、重复编号，均须被点名；一致集合必须通过。

## 它做不到什么

- **不验证包字节是否符合预期裁决**：那是回放验证器的职责。
- **不判断 stray 目录是否会被 runner 忽略**：运行时作用域由 corpus scope 测试负责。
- **不复核 grounds、coverage 或证据索引**：那些由对应对账轴负责。

## 复现

```bash
python tools/audit_oracle_case_directory_reconcile.py
python -m pytest tests/test_oracle_case_directory_reconcile.py -q
```
