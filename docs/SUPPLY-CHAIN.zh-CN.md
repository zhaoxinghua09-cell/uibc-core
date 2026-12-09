# 供应链证据：跑出来的和没跑出来的

本页对应《UIBC 世界级建设计划（十八） 软件供应链安全与可验证交付体系》。英文主页 [SUPPLY-CHAIN.md](SUPPLY-CHAIN.md) 由 `tools/supply_gate.py --write` 从 `governance/` 记录生成；本页手写。

## 一句话读数

`SUPPLY OK: attacks 8/8 PASS, reproducibility DIFFERS, acceptance DONE 5 / NOT_MET 3 / UNKNOWN 0`

gate 绿不代表"供应链可信"，只代表**每一条主张都指向一个能打开的东西**。三条 NOT_MET 就明晃晃写在页面上。

## 依赖

运行时依赖 **0**（标准库 only，`uibc_core` 下无第三方 import）。构建/测试/lint/CI 四条依赖全部登记版本、来源、许可证与风险。

诚实的部分：pytest、setuptools、ruff 三条**都没有哈希锁定**，记 MEDIUM，逐条写"接受并说明理由"，理由里直接写明"未做哈希锁定"。没有 HIGH 项，也不需要编一条 HIGH 出来表演处置。

## 构建

同一台机器、同一 venv、连建两次 sdist：

- 成员内容：**全同**（0 个成员摘要不同）
- 归档字节：**不同**（`DIFFERS`）
- 原因：gzip 头写墙钟时间、tar 每个成员写 mtime，且未设 `SOURCE_DATE_EPOCH`
- 报告：`docs/BUILD-REPRO-DIFF.md`

这就是执行令第三节第 6 条要的"产物差异报告"。**跨机器复现没有做**，所以验收第 6 条是 NOT_MET，不是 DONE。

顺带修掉一个真 bug：`tools/gen-sbom.py` 里的版本正则把 `\s` 写成了 `\\s`，导致 SBOM 根本生成不出来（报 "cannot find `__version__`"）。修好后 `sbom.spdx.json` 正常产出，125 个文件入库。

## 发布

0.5.8 链上八样东西齐全：commit `f089f1a`、CI 结果、依赖清单、构建环境、产物 sha256、变更记录、安全审查。

来源证明这条是**ABSENT**：`tools/check_pypi_provenance.py` 实查，PyPI 上 `uibc_core-0.5.8-py3-none-any.whl` 与 `.tar.gz` 的 attestation 端点都 404，即 "2 of 2 file(s) lack provenance"。所以验收第 5 条 NOT_MET，并写明"补它需要授权一次真发布并走 trusted publishing"。

## 八类攻击模拟

| 攻击 | 结果 | 怎么验的 |
|---|---|---|
| 恶意依赖注入 | PASS | 带 `subprocess.run` 的 setup.py 被标记；干净的 setup.py 不误报 |
| 依赖版本劫持 | PASS | 同一包名两个哈希 / 哈希与钉值不符被标记 |
| 构建环境污染 | PASS | 环境里出现 `LD_PRELOAD` 被标记，普通环境不误报 |
| 发布产物替换 | PASS | 下载产物摘要与记录不符被标记 |
| 签名伪造 | PASS | 非钉定密钥的签名被拒、篡改消息被拒、真签名通过 |
| 仓库权限滥用 | PASS | `permissions: write-all` 被标记，只读工作流不误报 |
| CI 工作流注入 | PASS | `pull_request_target` + head checkout + run 三步齐备被标记 |
| 第三方适配器恶意行为 | PASS | 模块级 socket 被标记，纯函数适配器不误报 |

每一条都是"攻击夹具被抓 + 良性对照不误报"两条同时成立才算 PASS。**这不是实战入侵**：不联网装包、不执行工作流、不动仓库权限，检测器层面而己，记录里写明了这条边界。

## 职责分离

`verifies` 图无环、无自证。uibc-core 验 bench / AITB / ORB；evidence-engine 归集四个组件但不被任何一个反向验证。最初的数据里 `core ↔ aitb`、`core ↔ bench` 互相验证，被 `CIRCULAR_PROOF` 当场判红——这条判据抓到了我自己写的数据。

## 验收八条

DONE 5：依赖清单、高风险处置、构建可追溯、产物可校验、攻击测试有结果。
NOT_MET 3：关键版本来源证明（PyPI 无 attestation）、独立环境复现（只做了同机两次）、外部验证者可复核（仍无第三方）。

## 明确没做

跨机器复现、跨组织构建比对、真实发布并取 provenance、第三方对关键证据的独立复核、ORB 部署层的供应链审查（ORB 尚无部署）。