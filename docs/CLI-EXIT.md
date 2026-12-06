# CLI 退出码与信封一致（CLI Exit Contract）

**一句话**：CI 门禁读进程退出码，报告读 JSON 信封；此前没人核对两者是否同源。`ok` 摘要必须等于所有行 `ok` 之与，`passed`/`refused` 必须等于行计数，退出码必须与信封 `ok` 一致——摘要与行、退出码与摘要，两条链都不许各说各话。

## 为什么要有这一件

runner 有两类消费者：门禁按退出码决定放行还是拦下，报告按解析出的 JSON 写结论。两者此前是各自读取的：runner 可以吐出 `ok: false` 却仍退出 0，也可以每行都 `ok` 却退出 1。按退出码判断的门禁，看到的答案会和按 JSON 判断的报告不一样。

## 五条检查

| 检查 | 断言 |
|---|---|
| `ok:boolean` | 摘要 `ok` 是布尔值 |
| `ok:matches-rows` | 摘要 `ok` 等于所有行 `ok` 的合取；摘要不能与自己的行打架 |
| `counts:passed-matches` | `passed` 等于 `ok` 行的数量 |
| `counts:refused-matches` | `refused` 等于被拒绝行的数量 |
| `exit:agrees-ok` | 退出码 0 当且仅当信封 `ok` 为真，否则 1 |

## 对照

在合成信封上：摘要 `ok` 与行不符、`passed` 计数与行不符、`refused` 计数与行不符、退出码与摘要不符，四类都必须被点名。

## 它做不到什么

- **不判断判词对不对**：只核对摘要、行计数与退出码三者是否同源；某例该不该 `FAIL` 是 oracle 线的事。
- **不保证退出语义适合所有门禁**：本 runner 的 `ok` 语义是"每例都按预期表现"，`passed` 是行为正确行数，不是"无失败"；门禁若需要别的阈值，要另接判定。
- **只跑本机一次**：退出码是否在另一台机器、另一个解释器版本上仍与信封一致，属外来 runner 契约线，需外人在其机器上出证。

## 复现

```bash
python tools/audit_cli_exit.py        # 五条，末行 READY
python -m pytest tests/test_cli_exit.py -q   # 7 passed
```
