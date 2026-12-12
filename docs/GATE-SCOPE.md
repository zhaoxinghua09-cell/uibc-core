# 门看见的是提案，还是落地的那一笔

`tools/check_workflow_scope.py` 回答一个问题：**这个工作流会不会自动在 main 变成的那棵树上跑？**

## 为什么问这个

2026-12-10 的实测：`.github/workflows/dco.yml` 只听 `pull_request`。#850 合并时被 squash 成一条新提交、新消息，`Signed-off-by:` 一条都没留下，而 PR 上 28 项检查全绿。随后用仓库自己的判器量已发布的历史：

```
python3 tools/check_dco.py b1aabd9d..1061b3ab
DCO: 2 commit(s) checked, 1 signed, 1 unsigned
```

判器没错，红的是「谁在什么时候跑它」。提案通过不等于落地通过：squash 会重写提交与消息，任何只在提案上跑的规则都可能被合并本身弄坏，而没有任何东西回头再判一次。

## 规则（写在工具里，不写在人脑里）

- **看得见落地**：有 `push` 且分支过滤覆盖默认分支（完全不带 `branches` 也算覆盖），或有 `schedule`（它跑在默认分支的尖端，可能晚一天，但判的是落地的东西）。
- **需要别的东西先发生**：只 `pull_request`（判提案）、只 `workflow_dispatch`（等人按按钮）、只 `workflow_call` / `workflow_run`。
- **读不懂就是没看见**：触发块解析失败的文件归为 unreadable，算红——一个被跳过的文件是一个没人判的文件。

`workflow_dispatch` 不算的理由要单说：它确实会在 main 上跑，但只在有人按的时候跑；任何一次合并都不触发它，所以合并这一笔仍然没人判。

## 例外必须写下来

`docs/workflow-scope-dispositions.json` 里每条 `keep` 写明：这个工作流为什么不需要自己看见落地。理由过期（该工作流现在也看落地了）与没有理由一样是红的（退出码 8）。当前两条：

| 文件 | 为什么它可以不看落地 |
|---|---|
| `trusted-verify.yml` | 判器是 base 树的代码，必须拿 PR 声称的 base 去装；push 上没有「另一侧」可独立取出，改成在落地提交上跑就是让它给自己打分 |
| `one-click.yml` | 手动演示按钮，不是门；让它自动跑会把「某人点了按钮」伪装成「main 上这一版通过」 |

## 当前读数

```
21 workflows: 19 see what lands on main, 2 need something else first
SCOPE OK: every workflow that does not see the landing says why (2 keep, reasons set 2026-12-10)
```

19 与 2 都在这里，没有把「没有被漏掉的门」和「没有门需要解释」印成同一句话。

## 它不做什么

它不问这个工作流**判得对不对**。它只问：main 变成的那棵树，有没有东西自动去判。

至于「跑起来了」和「拦得住」的差别，是分支保护的事，不是这个工具的事——见下一节，那里记着 2026-12-11 之前它确实拦不住。

## 没有 base 的时候判哪一笔

`dco.yml` 在 push 上取 `github.event.before` 当 base；分支第一次被推、或手动 dispatch 时，这个值是四十个零，没有可比的一侧。原来的回退是 `--all`，等于「把整部历史都判一遍」。2026-12-11 实测这个回退在这座仓库上的读数：

```
python3 tools/check_dco.py --all
DCO: 1090 commit(s) checked, 12 signed, 1066 unsigned, 12 bot-exempt
exit 1
```

1066 条历史提交没有 trailer，而且不会再有——它们写在 DCO 落地之前。也就是说 `--all` 当回退，这门在任何零 base 的事件上都恒红，而且红在一堆与本次落地无关的提交上：**判了很多，却没有指出落地的究竟是哪一笔**。这与本文件开头那个问题是同一个：门看不见落地。

所以回退改成只判落地的那一笔，工具为此加了 `--commit SHA`（`git rev-list --no-walk`，不走祖先，根提交也能用）：

```
python3 tools/check_dco.py --commit HEAD
DCO: 1 commit(s) checked, 1 signed, 0 unsigned, 0 bot-exempt
exit 0
```

`--all` 保留为审计历史的用法，不再是门的回退。三条断言把它钉在测试里：`--commit` 只数一条、未签名的那一条仍然红、`--all` 在同样的历史下会红——并且 `dco.yml` 的零 base 分支里不许出现 `check_dco.py --all`。理由（1066）写在 YAML 的注释里，因为理由过期与没有理由是同一件事。


## 跑起来了，不等于拦得住

2026-12-11 之前，`sign-off` 已经在 main 的落地提交上跑，但 `dco` 与 `lint` 不在必需 contexts 里，所以它红了也只是红：**判器看得见落地，却没有否决权**。这一节记的是把它变成门的实测过程，包括一次失败。

分支保护读数（`GET /branches/main/protection`）：

```
strict=True
contexts: test (3.13) | second-implementation | container-check | sdist-self-check
enforce_admins=False
```

第一次 PUT，只在 contexts 里加上 `sign-off` 与 `lint`，`enforce_admins` 保持 False。随后做负控：造一笔没有 `Signed-off-by` trailer 的提交，开 PR **#861**。

```
sign-off: failure
merge:    MERGED=True
```

红了却合进去了。原因是这个 token 是管理员，而 `enforce_admins=False` 意味着管理员绕过所有必需检查——**规则写在纸上，唯一能按按钮的人不受它约束**。那笔提交只带了一个 fixture 文件 `docs/_NEGCTL-UNSIGNED.md`，随即用 PR **#862** 回滚（`main` = `736771d9`），回滚提交本身带签名。

于是把 `enforce_admins` 改成 `true`，再读数：

```
enforce_admins=True
contexts: test (3.13) | second-implementation | container-check | sdist-self-check | sign-off | lint
```

负控二：再一笔无 trailer 的提交，PR **#863**。

```
sign-off: failure
merge:    HTTP 405 {"message":"5 of 6 required status checks have not succeeded: 1 failing."}
```

这一次合不进去。PR 关闭、分支删除，fixture 没有落地。

结论三条：

- 必需 contexts 里现在有六个，其中 `sign-off` 是判「落地那一笔」的，`lint` 是判整棵树的；
- `enforce_admins=true` 才让规则对能按按钮的人生效，代价是红了真的合不进去——包括自己；
- 负控一那次误合是实测证据，不是传闻：它证明「加进 contexts」单独不够，绕过路径必须一起关掉。回滚没有抹掉这条记录，`main` 的历史里两个提交都在。

### 门判的是提案，不是落下来的那一笔

上面这条结论刚写完，它自己就被证伪了一次。合并之后去读 main 的头：

```
073e33bb  sign-off = completed/failure
committer = GitHub <noreply@github.com>
```

PR 头 `c8a90f20` 上 `sign-off` 是 success，main 头上是 failure。差在哪：squash 合并**新造**了一个提交，它的 committer 是 GitHub，消息是 PR 标题加合并人写的正文。我们给 PR 加了必需检查，但没有一个地区把「落下来那一笔」也判一遍——它其实在判，只是判红没有任何人看。

本地复现两遍，同一个提交、两条路径：

```
$ check_dco.py "e861f278..073e33bb"            # 提案路径
UNSIGNED 073e33b  ...
DCO: 1 checked, 0 signed, 1 unsigned, 0 bot-exempt, 0 platform-exempt
exit=1

$ check_dco.py --allow-platform "e861f278..073e33bb"   # 落地路径
PLATFORM-EXEMPT 073e33b  ...
    committed by GitHub on merge, not by a person
DCO: 1 checked, 0 signed, 0 unsigned, 0 bot-exempt, 1 platform-exempt
exit=0
```

修法有两条，都写进了工具里：

- 落地路径显式传 `--allow-platform`：committer 是 `GitHub <noreply@github.com>` 的提交可以不带 trailer，但**单独计数**列出来，不混进 signed；
- 提案路径永不传这个参数。谁想在提案里冒充平台，先得改 workflows 文件，而那是另一道门的事。测试里钉了这条：同一段范围，带 flag 是 0，不带 flag 是 1 unsigned。

历史里 `--all` 仍是 `1098 checked, 14 signed, 1072 unsigned, 12 bot-exempt, 0 platform-exempt`——`0 platform-exempt` 就是「这个豁免永远走不到审计历史的路径上」的读数。

还没解决的：`--allow-platform` 信任的是 committer 字段，而 Git 允许任何人设置它；它现在是安全的，只因为唯一能往 main 直接推的人是平台自己。若哪天开了直接推送的口子，这条豁免要跟着收。

### 问 GitHub 的那个工具，被这次改动落下了

`tools/check_branch_policy.py` 是「去问 GitHub main 到底怎么护着」的工具。它里面写死了一张单子：required contexts 四个。`#864` 之后真实是六个。

```
PROMISED_CONTEXTS  四个（2026-12-08 的读数）
实际 required      六个（#864 加了 sign-off 和 lint）
```

于是它会对一个**已经丢掉 sign-off 和 lint 的分支**回答 `VERDICT: AS EXPECTED`。一个把昨天的策略钉死、并称今天的读数不对的判器，比没有判器更坏：它报的是一个没人问过的读数，还叫它一致。

同一处还有第二个漏判：`enforce_admins` 它根本不看。`#861` 就是这么合的——`sign-off` 判红，合了，因为合并用的账号是管理员。**规则对唯一能按按钮的人无效时，它描述的是意图，不是行为。**

改法两张单子一起补齐：contexts 六条（各自带上它守的那句话），`enforce_admins` 必须为 `enabled`。测试钉住两侧：老的「四个」读数必须被拒（正好两条，点名 `sign-off` 与 `lint`），管理员豁免必须被点名。

### 「有规范、未接」这句，今天到期了

`did:wba` 在这套文件里一直有两种写法，两种都对过：`docs/DID-LANDSCAPE.md` 把它排在 P1「有公开规范、分支未写」，`adapters/a2a/README.md` 把它列在「仍拒」里。2026-12-12 分支落地之后，这两句同时变成新的旧否定（stale negative）——不是因为它变好了，而是因为我们这边的「未接」不再成立。

落地的东西：ANP 2.5.2 的读法与 `did:web` 同一条规则（`:`→`/`、无路径补 `/.well-known`、末段 `did.json`、端口 `%3A` 解码），所以共用同一个 URL 构造器和同一套护栏：只走 https、禁降级跳转、2 MiB 上限按传输后实测、`document.id` 必须等于 DID、私有主机名即便调用方自带 fetcher 也拒（`tests/test_did_wba.py` 10 条，其中一条专门钉「注入 fetcher 也不能绕过主机策略」）。

不同的一处是 `e1_` 路径型：规范要求顶层 `proof` 是 `DataIntegrityProof` + `eddsa-jcs-2022`。

> **2026-12-13 更正**：下面这段原本写「本构建没有 JCS 规范化，验不了」。`uibc_core/di_eddsa.py` 落地后这句已经不成立，现按实测重写；原句留在此处以示当时的判据，不复用。

```
did:wba:example.com:user:alice            VERIFIED        文档 id 对上
did:wba:…:e1_abc（无 proof）              INVALID/DIDError 缺 proof 直接拒
did:wba:…:e1_abc（文档自带公钥、签名对）    VERIFIED        eddsa-jcs-2022 真验过
did:wba:…:e1_abc（签名对不上/套件不对）      INVALID         验失败不是「测不了」
did:wba:…:e1_abc（键不在文档里、只给引用）   INCONCLUSIVE    解引用是另一步，不猜
```

后两种状态是这一节真正要守的线：把「抓到了」写成「验过了」是塌缩，把「验不过」写成「测不了」是另一种塌缩——两种都塌，方向相反。

连带改掉的三处测试：`tests/test_did.py` 两处与 `tests/test_identity_adapter.py` 一处，原本拿 `did:wba` 当「不支持方法」的标准样例。它们现在换成 `did:webvh`——它仍然真的有规范、真的没写分支。**如果不换，这三条会因为解析器退步而继续通过**，那才是测试最坏的死法。

### 「可验证历史」这四个字，拆成两层才敢写

`did:webvh` 是 `did:web` 的升级版：日志 `did.jsonl` 一版一行，每行带 `versionId = N-<multihash>`，哈希的输入是「本条去掉 proof、`versionId` 换成上一版的 versionId（首版换成 SCID）」的 JCS 规范化；SCID 则是把首版里的占位符还原成 `{SCID}` 再哈希。2026-12-13 落地的是这一层的**逐条校验**：entryHash、编号无缺口、单横线、`versionTime` UTC 严格递增且不超未来 5 分钟、SCID 由首版重算、预轮换的 `updateKeys` 必须哈希进上一版 `nextKeyHashes`（且激活期间不许省略 `updateKeys`——省略就是绕过承诺）。

**没落地的是签名层。** 条目与见证人的 proof 都是 `eddsa-jcs-2022`，本构建没有签名路径，所以：

```
链与参数全过、签名没验   INCONCLUSIVE   （不是 VERIFIED）
```

读法上最容易糊的一步是「哈希对上了」被当成「是本人写的」。`verify_log()` 返回 `signatures_verified=False` 并把两项未验写在 `unverified` 里，适配器再把状态压到 `INCONCLUSIVE`。**规则：任何一层没测，上层就不许报绿色。**

锚这一点的是规范原文里自己的向量：DIF v1.0 印了一条 preliminary entry 与它应得的 entryHash `QmQ6FJ4fk2xheSSQoEjVpTgx9AQPKhJgtR9hn1nr4EeCrZ`。本仓的 JCS、multihash 前缀、base58btc 三个零件只要有一个不对，这个向量就复现不出来——测试钉的就是它，而不是「我们实现了 JCS」这句自述。

本轮还踩到一个真坑：占位符还原不能按「整串相等」判。首版里 `{SCID}` 是**嵌在**字符串里的（`did:webvh:{SCID}:example.com`），按相等判只会把 `parameters.scid` 换回去、`state.id` 换不回去，于是重算出的 SCID 与 DID 声称的差一位——一个只在自己生成的日志上才复现的错。改成子串替换后，规范向量与自洽测试同时过。

### 签名层落地（2026-12-13）：`eddsa-jcs-2022` 与见证人阈值

上一轮把 `did:webvh` 的链验完了，明写「签名没验、所以 `INCONCLUSIVE`」。这一轮把签名层补上，补的方式是**先让验签器自己挨打**：测试用真 Ed25519 键签真条目，然后要求它接受好的一份、并按名字拒掉坏的几份（签名错、签名人没被授权、套件写错、proof 缺失、签名是从别的文档搬来的）。只见过「有效」样例的验签器，等于没测过。

判据三处，都取自规范原文而不是自述：

1. **授权键是「当时的」，不是「最新的」**。预轮换激活时用本条自己的 `updateKeys`，否则用上一版的——所以一把密钥不能在它自己出现的那一版之前签发任何东西。
2. **见证人 proof 签的是 `{"versionId": <它自己的 versionId>}`**（参考实现 `didwebvh-ts` 同此），不是整条记录、也不是日志条目。签错对象一律丢弃，不计数。
3. **阈值按「每人一次」算权重**：一个人交三份 proof 是一票；某版本 N 的 proof 只覆盖 ≤N，反向不成立；`versionId` 不在日志里的 proof 直接忽略——规范写明未发布的条目不能给先前版本背书。

三种状态，不许合并：

```
链+签名+阈值全过                       VERIFIED
日志声明了阈值、但 did-witness.json 拿不到   UNRESOLVED（我们没测到，不是 DID 错）
阈值不够 / 签名验不过                    INVALID（验过了，结论是无效）
```

补签名层时踩到一个只在真签下才露的坑：`proofValue` 是**裸 multibase**，而 `_multibase_decode` 会剥掉前两字节 multicodec——用它解码 64 字节的签名会得到 62 字节，报「got 62」。这个错在自己的验签器上只会表现为「一律不通过」，很容易被误读成「签名算法不对」。换成 `di_eddsa.decode_multibase` 后才对齐。

还有一条边界必须留在报告里：**测试里的见证人是我们自己造的键**。验签与阈值是真的，见证是假的——所以本轮不宣称「有第三方见证过这条链」。

### 一个不读的字段，就是一处可以撒谎的地方（2026-12-13）

跨语言变异扫描（`tools/cross_lang_mutant_sweep.py`）只在有 Node 的机器上真跑。这台机器这一轮第一次把 Node 装上，它立刻交出一条读数：`blank-string` 这种变异在三个抽样用例上全部变成两边不一致——JavaScript 侧 S1 `FAIL`，Python 侧 S1 仍 `PASS`。

原因不在变异，在我们自己。JS 停在 S1 上读 `manifest.schema`，名字不是 `uibc-core/` 就判结构不合；Python 的 S1 从来没读过这个字段，它评的是「声明的文件在不在、有没有多出文件」。所以把 `schema` 清空、改名或换掉之后，Python 仍打印「all required files present, no undeclared files」。这和 `min_verifier_version` 那条是同一类错：**对一个字段没意见，不等于这个字段是对的**——只是没人问过它。

改法照旧是两边同时改，否则只是把一边的严格挪到另一边：

* `uibc_core/verify.py` 的 S1 现在读 `manifest.schema`：缺失、为空、或不是本验签器实现的族（`uibc-core/*`、`uibc.attestation/*`）都进 S1 的问题清单，并把读到的原值写进 `detail`；`uibc.attestation/` 放进来是因为 `tools/attest.py` 自己就在写这一族，S1 判的是布局名字，不是载荷。
* `tools/verify-js/verify.mjs` 从「只认 `uibc-core/`」改成同一条已知族清单，并把报错里带上原值——上一版只说「不是一个 uibc-core schema」，不说读到的是什么。
* `tests/test_verify_schema_name.py` 把这条钉住：空串、缺失、外族名都 FAIL 且点名；已知族仍 PASS；有 Node 时以 JS 的 S1 结果做同样的断言。

边界：这一条只判「包说没说它是哪一族」，它不证明载荷符合那族规范。

### 顺序靠人记，迟早会错一次（2026-12-13，同轮）

看板（`docs/OUTSIDER-BOARD.html`）里嵌的是收据的快照，所以「重封收据 → 再渲染看板」这个顺序是硬要求。它此前只写在文档里，靠操作的人记：这一轮两版都栽在同一处——最后一次 `--stamp` 改了收据的 `tree_sha256`／`content_sha256`，看板还是旧的，于是 `sdist-self-check` 里 `test_the_page_matches_the_receipt` 报 `page says d31f838a…, receipt says 70de5e33…`，而仓内同一棵树在别的机器上是绿的。

改法不是再写一遍顺序，而是把顺序去掉：`outsider_rerun.py --stamp` 成功后，若看板存在就顺手按刚封的收据重渲染一次，重渲染失败则整条 stamp 返回 1。看板本身在收据摘要的排除名单里，所以「先渲染再提交」不会把收据再弄脏——这条闭环现在由工具保证，不由记忆保证。

### 规范与它自己的测试向量打架时，跟谁走（2026-12-13）

`did:pkh` 这轮接的是一条纯离线方法：标识就是 CAIP-10 账户，文档由查表推导，不取任何东西——和 `did:peer`、`did:key` 同一个性质，所以能被任何人多年后逐字节复现。

接的过程中遇到一处必须先讲清的矛盾。规范正文（"Read (Resolve)" 段）说：一个验签方法，id 是 `<did>#blockchainAccountId`，只列在 `authentication` 与 `assertionMethod` 两条关系下。而同一个仓库自带的测试向量里：四条关系全列；Solana 与 Tezos 的文档还多出一条参数方法（`#SolanaMethod2021`、`#TezosMethod2021`），Solana 的第一条方法 id 后缀是 `#controller` 而不是 `#blockchainAccountId`。

两边挑一边悄悄实现，产出的字节就只有自己认。本仓跟**向量**走：向量是外人能 diff 的物件，正文是描述。差异写进 `docs/DID-LANDSCAPE.md`，`verificationMethod[0]` 始终是正文说的那一条，只要正文那一份的调用方读第一项即可。

十个官方向量（arweave、bip122×2、eip155×3、solana、tezos×3）已收进 `tests/fixtures/did-pkh/`，`SHA256SUMS` 钉住，测试要求**逐字节相等**而不是"字段差不多"。收的过程中被向量纠正了三次：

* arweave 地址是 **base64url**，不是 base58——用 base58 解码器会直接报非法字符，而只查长度会放行一个意思完全不同的 base58 串；
* bip122 的版本字节随链走：Bitcoin 主网 p2pkh/p2sh 是 `0x00/0x05`，Dogecoin 是 `0x1e/0x16`。把 Doge 地址放在 Bitcoin 创世哈希下面，checksum 是好的，但它指的是另一条链，必须拒；
* tezos 的 `tz1/tz2/tz3` 版本前缀是**三字节**（`06a19f`、`06a1a1`、`06a1a4`），不是两字节。按两字节判会把真地址判成 23 字节而拒掉；而只按字符串前三位判，会把 `tz1…` 改名的 `tz2` 地址放过去。

还有一处不在规范里、属于我们的边界：Solana 的账户 id **就是** Ed25519 公钥，所以那条签名真能验（`verify_signature`）；eip155/bip122/tezos/arweave 只公布键哈希，从签名还原公钥要 secp256k1 recovery 或 BLAKE2b 派生，本构建没有——那里 `verify_signature` **抛错**而不是返回 `False`，因为 `False` 会被读成"签名是错的"，而实际是"什么都没验"。

链上归属（账户是否真存在、余额、谁控私钥）一条都没查。这一条写在文档里，不靠读者猜。

#### 同一次推送里被 Windows 拒掉的东西（2026-12-12，PR #901）

上面说"跟向量走"，第一版就是把向量的**文件名**也照抄下来：每个文件叫 `did:pkh:…jsonld`。git 接受冒号，Linux 接受冒号，CI 里的 `windows-probes` 与 `windows-clone-bytes` 两个作业当场拒了：

```
invalid path 'tests/fixtures/did-pkh/did:pkh:arweave:7wIU:kY9RAgTJEImkBpiKgVeXrsGV02T-D4dI3ZvSpnn7HSk.jsonld'
git.exe failed with exit code 128
```

也就是说，在那个分支上，Windows 上根本 `git clone` 不出来。这不是风格问题——本仓对外的说法之一就是同一棵树在三个平台都能取下、都能复跑；一个只有 Linux 能检出的固定物把这句话证伪了。

改法是只改本地文件名（`:` 折叠成 `_`），**文件字节一个没动**，`SHA256SUMS` 仍按上游原名逐行钉住，测试用一张折叠表把上游名映射到本地名，然后照旧逐字节比对。另加一条守卫：`tests/fixtures/` 下任何名字只要含 `: < > " | ? * \` 或以 `.`/空格结尾就判红。

写进这一节的原因：这类错误自己跑十遍全量都看不见（Linux 上全绿），只有"在另一台机器上从零克隆"才暴露。凡是把外部产物搬进仓库，先问一句"换个文件系统还叫这个名字吗"。
