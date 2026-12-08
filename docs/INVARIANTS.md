# 十条安全不变量：定义在哪、哪条命令能把它跑红、现在什么读数

> 2026-12-08 建。执行令五 §3 要求"至少建立以下不变量"，并写明"所有不变量都必须对应自动化测试和失败案例"。
> 这一页就是那张对照表：**每一条不变量后面跟一条命令，命令跑得通才算数；没有命令的，这里直接写"没有"。**
>
> 全部读数在本机 2026-12-08 实跑（Windows 10 / Python 3.13.16 / main `fff4356`），日志留在 `D:\_uibc_push\adv\`。

---

## 怎么用这一页

```
python tools/redteam_suite.py             # 16 个对抗用例，逐条打印 PASS/FAIL 与判据编号
python tools/mutation_gate.py             # 25 个"必须被拒"的形状
python tools/state_collapse.py            # 三值状态合并表
python tools/decision_kernel_smt.py       # 需要 z3-solver==4.13.0.0
python independent_verifier/cross_check.py
python tools/verify_tree_algebra_exhaustive.py
python -m unittest tests.stress_test
```

一条不变量**只有一条命令**是不够的：命令绿了只能说明"这一类输入被挡住了"，所以每行都写了"已知边界"，说清楚它没覆盖什么。

---

## 一、未授权操作不得被认定为已授权

- **定义**：`docs/TRUST-STATE-MACHINE.md`、`docs/DELEGATION.md`、`docs/AUTHORITY-QUORUM.md`。
- **命令**：`python tools/mutation_gate.py`
- **读数**：`OK every forbidden shape is refused 25/25`；`OK nothing forbidden is accepted silently []`；`OK no refusal happens at the wrong layer []`。
- **失败案例**：`tools/out/mutation_controls.json` 里每条 forbidden shape 的拒绝位置都在期望的那一层。
- **已知边界**：这 25 个形状是"文档形状"，不是"权限语义"。真正的越权（拿 A 的凭证替 B 签字）由 `redteam_suite` 的 RT12（换钥重签）覆盖，判据是 `S6`；**跨主体委托链的越权没有专门用例**。

## 二、缺失证据不得被解释为通过

- **定义**：三值语义，`docs/verdict-and-seal-semantics.md`、`docs/ABSENCE.md`。
- **命令**：`uibc verify <pkg>`（不给密钥）
- **读数**：`"result": "INCONCLUSIVE"`，`"statement": "No violation was detected, but verification is incomplete..."`，退出码 **1**。同一包给 `--key` 时 exit 0。
- **失败案例**：`tests/test_absence.py`（缺文件、缺索引、缺封签三种缺失各一条）。
- **已知边界**：`INCONCLUSIVE` 与"验证器自己崩了"在退出码上都是非零，调用方若只看 `rc != 0` 就分不清"没查完"和"查不了"。区分要看 JSON 的 `result` 字段。这是接口设计上的已知粗糙处。

## 三、签名无效不得被解释为有效

- **定义**：`docs/CHECKS-REFERENCE.md` S6。
- **命令**：`python tools/redteam_suite.py`
- **读数**：RT04（声明 Ed25519 实为 HMAC）→ `FAIL S6 trust=unattested`；RT12（换钥重签 + 验证方钉住原公钥）→ `FAIL S6`。
- **失败案例**：`tests/test_fixture_expectations.py` 的 keyswap 两条。
- **已知边界**：**HMAC 封签在没有密钥时无法判定**，此时答案是 `INCONCLUSIVE` 不是 `FAIL`（见不变量二）。这不算漏洞，但意味着"对称封签 + 不给密钥"这个组合下，外部人拿不到 PASS 也拿不到 FAIL。

## 四、未知状态不得自动转换为 PASS

- **定义**：`docs/VERDICT-VOCABULARY.json`、`docs/TRUST-STATE-MACHINE.md`。
- **命令**：`python tools/state_collapse.py`
- **读数**：合并表里 `UNSUPPORTED=REVOKED`、`INCONCLUSIVE=REVOKED`、`UNRESOLVED=UNSUPPORTED`、`EXPIRED=INVALID`——**没有任何一条把未知合并成 PASS**。
- **失败案例**：`docs/VERDICT-VOCABULARY-VALUE.md` 记录了为什么不用布尔。
- **已知边界**：合并规则本身有测试，但"新加一个状态忘了进合并表"没有守卫（没有 exhaustiveness 断言）。加状态时靠人记得。

## 五、已撤销身份不得继续被当作有效身份

- **定义**：`docs/TRUST-STATE-TRANSITIONS.json`、生命周期状态机（S3）、`docs/governance.md` §3 的撤销覆盖层。
- **命令**：`python -m unittest tests.test_revocation_list tests.test_key_revocation_list tests.test_revocation_delta tests.test_f6_rotation_revocation tests.test_revocation_overlay`
- **读数**：`Ran 20 tests in 12.8s — OK (skipped=1)`。含密钥轮换、撤销列表、增量撤销、覆盖层四类。
- **失败案例**：`tests/test_f6_rotation_revocation.py`（轮换后旧钥仍签名的包）。
- **已知边界**：撤销是**屏障不是分发**——覆盖层缺失时默认 `ALLOW`，`docs/KNOWN-LIMITS.md` 第 7 行自己写着这一点。判分器只看得见递给它的文件，包内无法自证"没有人撤销过它"。`--require-revocation-coverage` 把"缺失"变成 `HOLD(3)`，但**这个开关不在 PyPI 0.5.8 里**（见本节末）。

> **一条实测出来的落差**：`docs/KNOWN-LIMITS.md` 与 `governance.md` 都在教读者用 `uibc verify --require-revocation-coverage`，而 2026-12-08 从 PyPI 装到的 `uibc-core==0.5.8`（2026-11-27 上传）**不认识这个参数**，直接 `unrecognized arguments`。同名的 0.5.8 在仓库里是 2094 行 `cli.py`，装到的是 868 行。这不是文档写错，是"版本号指向两棵树"。

## 六、验证结果必须绑定被测对象和版本

- **定义**：`docs/RECEIPT-FORMAT.md`。
- **命令**：`uibc verify <pkg>` 的输出头部
- **读数**：`verifier_id / verifier_version 0.5.8 / spec_version uibc-core/0.3.3-proposal / spec_id ...@9d4aa389a2a6 / subject my-agent-001 / format_version 2`——对象、验证器版本、规范版本、规范摘要四件都在同一个 JSON 里。
- **失败案例**：`tests/test_doc_version_gate.py` 保证文档声称的版本与 `pyproject` 一致。
- **已知边界**：`subject` 是包内自称，不是外部可信标识。它证明"这个包说自己是 my-agent-001"，不证明"my-agent-001 就是它"。

## 七、证据变更必须能够被发现

- **定义**：S4 逐文件哈希、S5 Evidence Root。
- **命令**：`python tools/mutation_controls.py`
- **读数**：11 个保形变异（重排、缩进、转义、换目录）**全部仍 PASS**（`0/11` 误拒）；F11 键名换大小写、F12 字符数≠字节数 **全部 FAIL**。也就是说"只动内容不动含义"不会误报，"动含义"一定被抓。
- **失败案例**：`python tools/verify_tree_algebra_exhaustive.py` → `2080 instances (every 1<=m<=n<=64), disagreements 0, VERDICT: SWEEP-AGREES`。
- **已知边界**：哈希只能发现变化，不能证明来源。这一条与"签名 + 可信密钥归属 + 撤销状态"合起来才构成来源判断——单独引用本行会夸大。

## 八、测试结果必须绑定规则版本

- **定义**：收据里的 `spec_id`（规范内容摘要）与 `tools/decision_kernel_smt.py` 输出的 `scripts digest`。
- **命令**：`python tools/decision_kernel_smt.py`
- **读数**：`properties proved 17`、`controls refuted 1 of 1`、`vectors modelled 45`、`excluded 14`、`disagreements 0`、`scripts digest 705bf4298f567350...`。
- **失败案例**：`controls refuted 1 of 1`——故意写错的一条控制式必须被 z3 反驳，反驳失败才说明模型没在证明任何东西。
- **已知边界**：`scripts digest` 绑的是生成证明的脚本，不是 z3 本身的版本；z3 换版本可能改变 `excluded` 集合。这行读数只在 `z3-solver==4.13.0.0` 下成立。

## 九、授权判断必须独立于评估分数

- **命令**：**没有。**
- **现状**：全仓 grep 不到一条把"分数"与"授权"绑在一起、或证明二者解耦的测试。`docs/FALSIFIABILITY.md` 讲了评分不进入判定，但那是文字，不是命令。
- **判断**：**这是十条里唯一一条"只有说法没有测试"的不变量。** 在我补上一条可跑的命令之前，对外不应声称这一条已成立。

## 十、任何无法确定的状态必须保留不确定性

- **定义**：三值语义 `PASS / FAIL / INCONCLUSIVE`，`trust_level` 另计。
- **命令**：`python independent_verifier/cross_check.py`
- **读数**：`AGREEMENT: PASS - spec determinism holds`；三个 `INCONCLUSIVE` 夹具（clean 无封签、HMAC 自洽伪造、Ed25519 内嵌钥）**两套实现给出同一答案**，且各自写明"这不是缺口，是正确回答"。
- **失败案例**：`tests/test_absence.py`。
- **已知边界**：两套实现**同作者**。差异测试能证明"实现之间一致"，不能证明"实现独立"。要做到后者，需要一份不是这个作者写的实现跑同一批向量——这一条属于 §7 的验收，目前为 0。

---

## 汇总

| # | 不变量 | 有命令 | 有失败案例 | 现在能说"成立"吗 |
|---|---|---|---|---|
| 1 | 未授权不认定 | 是 | 是 | 在 25 个形状内成立 |
| 2 | 缺失不读作通过 | 是 | 是 | 成立 |
| 3 | 无效签名不读作有效 | 是 | 是 | 成立（HMAC 无钥时为 INCONCLUSIVE） |
| 4 | 未知不转 PASS | 是 | 是 | 成立（新状态无守卫） |
| 5 | 撤销即失效 | 是 | 是 | 成立；覆盖层缺失时缺省 ALLOW，需 `--require-revocation-coverage` |
| 6 | 结果绑定对象与版本 | 是 | 是 | 成立（subject 为自称） |
| 7 | 变更可发现 | 是 | 是 | 成立（来源另计） |
| 8 | 结果绑定规则版本 | 是 | 是 | 成立（绑脚本，未绑 z3） |
| 9 | 授权独立于分数 | **否** | **否** | **不能声称** |
| 10 | 未知保持不确定 | 是 | 是 | 成立（独立性另计） |

**十条里九条有命令，一条没有。** 这条没有的不是忘了写，是确实不存在测试——写在这一页上，比在别处写"已完成"有用。