# 复跑记录：2026-12-12 `iaisp.teleinfo.cn` 全部返回 503

这是一份**dated record**（无 `facts: current` 标记），不参与 doc-facts 校验。
它记录的是"2026-12-12 那天我们试图复核 2026-11-26 的读数，没复核成"。

## 1. 命令与读数

```
python3 tools/probe_didcn_platform.py --run
recorded 11 cases at 2026-12-12T02:13:24Z
accepted_as_success=0 vc_skipped=0 empty_rejected=False agents=None upper_html=True
PROBE CHANGED: the finding in the letter no longer holds as recorded -- fix the letter, not the probe
```

逐例全部 `HTTP 503`、190 字节、`content-type: text/html`：

| 用例 | HTTP | 响应 |
|---|---|---|
| not a did / 纯数字 / 4096 字符 / did:web / did:key / did:example | 503 | `nginx` 的 `503 Service Temporarily Unavailable` |
| 引号 / 尖括号 / 路径穿越 / 合法但不存在的 did:bid | 503 | 同上 |
| 空串 | 503 | 同上（**不再**是 11-26 那天的 400） |
| `GET /api/public/ioa/agents` | 503 | 同上，`server: envoy` |
| `GET /API/PUBLIC/IOA/AGENTS` | 200 | 880 字节 `text/html`（前端 SPA 页，不是列表） |

站点根可用：`curl -o /dev/null -w "%{http_code}" https://iaisp.teleinfo.cn/` → `200`。
所以**不是本机断网**，是 API 上游不可用（或该路径对匿名调用关闭）。

## 2. 这份记录能说明什么，不能说明什么

**能说明**：2026-12-12 02:13Z 这一刻，`/api/public/ioa/*` 三个入口（列表、resolve-verify、大小写变体）
拿不到 JSON；11-26 记录的"10/10 非法串被当成成功"**无法在当天复跑**。

**不能说明**：平台改了行为。503 是"服务不在"，不是"判定变了"。既不能说 11-26 的读数错了，
也不能说它今天仍然成立——按仓库规矩，**不能复跑的读数只能当历史读数引用，不能当现状引用**。

## 3. 顺带抓到的一处歧义（已修）

同一时刻，离线检查仍然打印：

```
UNIQUENESS CHECK OK
```

它读的是 `docs/didcn-uniqueness.json` 里 2026-11-26T10:49:30Z 的记录，记录本身自洽，所以判 OK 是对的；
但一个只看到这行 `OK` 的读者会以为"平台今天也是 79 家、没有重复"。
这正是本仓反复记录的同类毛病：**"没判定"不能打印成"判干净"**。

修法（`tools/probe_didcn_platform.py::_record_line`）：两条离线判定都必须带上记录日期并写明不是活检查，输出变成

```
UNIQUENESS CHECK OK: record of 2026-11-26T10:49:30Z is internally consistent;
this is not a live check (--run / --uniqueness are)
```

记录缺 `probed_at` 时打印 `unknown time (the record names no probe date)`，不许自己填一个日期。
三条用例钉住（`tests/test_probe_didcn.py`，7 条）：日期出现在判定行、缺日期说"unknown"、`--check` 同样带日期。

## 4. 复核的正确顺序（平台恢复后）

1. `python3 tools/probe_didcn_platform.py --run` — 若仍 `PROBE CHANGED`，改的是**信**，不是探针。
2. `python3 tools/probe_didcn_platform.py --uniqueness` — 重新读列表，再写 `docs/didcn-uniqueness.json`。
3. `python3 tools/probe_didcn_platform.py --check` / `--check-uniqueness` — 离线复核记录与页面一致。
4. 只有第 1、2 步成功，才能说"信通院读取侧当前仍可复核"；否则只能说"2026-11-26 的读数"。

## 5. 这不是代码缺陷

`uibc_core/did_cn.py` 的 ABNF、线上 `agent:<base58>` 形态识别、七态映射都未改动，145 条身份码用例仍全过。
变的是外部服务可达性。**把它记成代码问题会误导下一个读的人**，所以单独成页、只写读数。
