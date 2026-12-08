# 282 条 DID 方法：公开解析端点普查（ENDPOINT-CENSUS）

分母 = W3C《DID Methods》登记册全量 282 条（2026-11-17 版）· 只读 GET · 复跑 `python tools/endpoint_census.py`

## 读数（2026-12-08，单次运行 99.3 s）

| 档 | 条数 | 含义 |
|---|---|---|
| ENDPOINT_OK | **4** | 规范里给了地址，实测 2xx |
| ENDPOINT_NOT_OK | 20 | 规范里给了地址，实测非 2xx（记状态码） |
| NO_PUBLIC_ENDPOINT_IN_SPEC | **227** | 规范里没有可打地址（相对路径 / SDK / 私有网关） |
| SPEC_UNAVAILABLE | 31 | 规范本身取不到（超时 / 404 / 403 / 非文本） |
| 合计 | 282 | `--check` 断言分母与四档枚举一致 |

可打的四条：`did:agentid`（getagentid.dev）、`did:ccp`（did.baidu.com）、`did:opena2a`（api.oa2a.org）、`did:oyd`（resolver.ownyourdata.eu）。四条响应都是 200，地址逐条记在 `docs/ENDPOINT-CENSUS.json`。

## 与 11-27 那次运行比：动的不是端点，是"读得到"

| 档 | 11-27 | 12-08 | 差 |
|---|---|---|---|
| ENDPOINT_OK | 4 | 4 | 0 |
| ENDPOINT_NOT_OK | 14 | 20 | +6 |
| NO_PUBLIC_ENDPOINT_IN_SPEC | 154 | 227 | **+73** |
| SPEC_UNAVAILABLE | 110 | 31 | **−79** |

可打的那四条两天一模一样，说明这四家是真活着，不是这一次碰巧通。真正变的是第三、四档：11-27 读不到的 110 份规范，今天读到了 79 份，而**其中 73 份读完发现规范里根本没有可打地址**——它们从"读不到"转进了"读得到但没地址"。所以：

1. **"读不到"里藏着"没有"。** 11-27 的 110 条不是"都是好方法、只是文档站抽风"，至少 73 条是"规范里就没有对外地址"。把这两件事混在一个档里，会让"取不到规范"看起来像"服务健全"。
2. **超时是读数的一部分，不是噪声。** 同一脚本两天两次跑，31 与 110 的差别几乎全在超时。所以 `--check` 只校验分母、枚举、OK 项 2xx，**不**把四档数字写进断言——数字会变，分母不会。
3. **规范里没写地址 ≠ 平台没有端点。** `did:cn` 规范只给相对路径 `/didservice/v1/did/get`，落 `NO_PUBLIC_ENDPOINT_IN_SPEC`；但它的平台解析接口另有实测记录（`docs/PLATFORM-PROBE` 系列）。这两句必须分开写，否则会把"文档没写"记成"服务没有"。

国家相关 7 条（`cn / cndid / bid / ioa / ctid / kr / andorra`）今天全部落 `NO_PUBLIC_ENDPOINT_IN_SPEC`：上一轮 `cn`、`cndid` 还在 `SPEC_UNAVAILABLE`，今天规范取到了，读完发现没有对外地址。

## 方法

- 取每条登记项的 `specification` 链接（`github.com/.../blob/` 自动换成 `raw.githubusercontent.com`）。
- 在正文里按四种"可打形状"找候选：`/1.0/identifiers/`、`/resolve/`、`didservice|did/resolve|resolve-verify`、`/api/..resolve|did`。
- 每条最多 3 个候选，首个 2xx 即止；并发 8，单请求 6 s，取规范两次尝试。
- **不对主机设黑名单**：第一版加了黑名单，把偶发超时放大成 146 条假的 `SPEC_UNAVAILABLE`，已废弃，原因写在脚本文件头。

## 自限

- 单次运行读数；超时项换个时段可能转为可读，复跑请重跑 `--run` 而不是只跑 `--check`。
- 只覆盖"规范里写出来的地址"，不覆盖只存在于 SDK 默认配置或厂商文档里的端点。
- 页面由 `tools/render_endpoint_census.py` 生成，`--check` 保证页面等于 JSON；手改页面会被判红。
