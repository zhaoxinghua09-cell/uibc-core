# 技术比较：十一维度，含"别人已有、我们还没有"

这份文件的规则只有一条：**每一格都要么指向一个能打开的来源，要么写"待核实"**。写得漂亮但没有来源的格子，等于没写。第三列（我们还没有）不是示弱栏，是待办清单的唯一可信来源——把这一列删掉，剩下两列就会自动变成宣传材料。

对照对象只取本轮真的读过原文的：IETF SCITT 架构（RFC 9943）、SCRAPI（`draft-ietf-scitt-scrapi-11`）、两份 SCITT 生态个人草案（AI-agent receipt、agent action capsule）、W3C VCDM 2.0。ISO/IEC 42001、ITU-T 与 LF AI & Data 尚未拿到可引用的条款文本，凡涉及它们的格子一律"待核实"，不猜。

| # | 维度 | 别人已有 | 我们已有 | 我们还没有 | 依据 |
|---|---|---|---|---|---|
| 1 | 收据的可验证结构 | SCITT 的 Receipt 由透明服务签发，用 COSE 签名，可被第三方离线验签 | 证据 Merkle 根 + 清单 Ed25519 签名，`verify` 重算两者 | COSE_Sign1 编码；COSE Receipt；与透明服务的对接 | RFC 9943；`uibc_core/verify.py` |
| 2 | 透明登记（谁在什么时候收了什么） | SCRAPI 定义了登记与收据发放的 HTTP 接口，多家实现已有互通试验 | 无 | 整套透明服务（登记、查询、收据解析） | `draft-ietf-scitt-scrapi-11` |
| 3 | 哈希链与等义攻击 | `draft-noa-scitt-ai-agent-receipt-00` 明确用 prevHash 链接收据、用签名检查点固定链尾，并**自己承认**单链检测不到 equivocation | 追加式生命周期日志，无 prevHash 链，无检查点 | 检查点；对 equivocation 的检测与表述 | 该草案原文；`governance/` 生命周期记录 |
| 4 | 拒绝也要留证 | `draft-mih-scitt-agent-action-capsule-00` 主张"被拦下的判定本身就是审计级证据"，每次判定（含拒绝）落一个 capsule | 拒绝包会拿到退出码与非零判定行 | 把"某次代理动作被拒"本身作为可携带证据对象 | 该草案原文；`docs/EXIT-CODES.md` |
| 5 | 凭证互操作 | W3C VCDM 2.0 是 2025-05-15 的正式 Recommendation，生态庞大 | 包内带身份、生命周期、证据，但不是 VC | `@context`、`credentialSubject`、proof suite；任何 VC 投影 | `REC-vc-data-model-2.0-20250515` |
| 6 | 身份模型 | DID 体系（版本本轮未核实） | 包内 Ed25519 公钥，随包携带 | DID 绑定；密钥轮换的可验证历史 | 待核实 |
| 7 | 风险治理口径 | NIST AI RMF 1.0（2023-01，NIST 称正随 AI Action Plan 修订）给出 GOVERN/MAP/MEASURE/MANAGE 四职能；AI 600-1 给出 13 类风险、400+ 动作 | 任务台账带模块/优先级/状态/证据等级，`ledger_check` 拒绝无证据的 VERIFIED | 子类级 crosswalk；MEASURE 的独立指标族 | NIST AIRC 页面；`tools/ledger_check.py` |
| 8 | 管理体系认证 | ISO/IEC 42001:2023 提供可认证的 AIMS 要求 | 无 | 条款映射（需授权副本）；任何认证 | 待核实（正文付费） |
| 9 | 判定与退出码契约 | 常见做法是 0/1 二值，或干脆不定义 | 每个可达退出码一条真命令，两套实现并排跑 | 4/5/6 三个码的夹具（EXPIRED/REVOKED/ERROR）仍未造 | `tools/exit_matrix.py`；`EXIT-CODES.md` §三 |
| 10 | 可复现性 | 多数签名工具不承诺逐字节可复现 | 示例包用 `SOURCE_DATE_EPOCH` 钉时钟，两子进程逐字节相同 | 跨机器（非 Windows）复现回执 | `examples/build_example.py`；`tests/test_example_is_reproducible.py` |
| 11 | 外部采用证据 | SCITT 生态已有多个组织提交的 profile 草案，属真实外部参与 | PyPI 30 日 2487 次下载、Star 11、Fork 2 | **外部开发者试用 0**；外部第三方复核 0 | `governance/adoption.json`；`docs/ADOPTION-FUNNEL.md` |

读法：第三列有 11 条，第五列有 6 条"待核实"。两个数字都不是失败——它们是这份比较唯一有价值的部分。第 11 行是最难看的：前十个维度都能靠写代码追上，这一行只能靠别人愿意用。

本轮还查到一个必须写下来的竞争事实：**AI-agent 证据这件事已经有人在 SCITT 里先提交了**（`draft-noa-scitt-ai-agent-receipt-00` 2026-06-23、`draft-mih-scitt-agent-action-capsule-00` 2026-06-13、以及 `draft-noa-…`/`draft-kamimura-scitt-refusal-events-02`、`draft-munoz-scitt-permit-profile-00`）。"把代理动作变成可验证证据"不再是空白地带，UIBC 若要在标准层面有位置，路线只能是"读他们的草案 → 逐字段比较 → 提出一个有测试支撑的差异点"，而不是另起一套词汇。