<!-- SPDX-License-Identifier: Apache-2.0 -->
# 一条命令、二十分钟、不需要相信我们

**写给谁。** 愿意跑一个自己读得懂的校验器、验一张不是自己写的收据、并把输出照实说出来的人。

**我们请你做什么。** 取 `docs/outsider-bundle.zip`，解开，运行：

    python -m pip install -r requirements.txt
    python verify.py --case cases/01-allow  --out allow-receipt.json --runner-name "你的名字" --runner-org "你的机构"
    python verify.py --case cases/04-tampered --out tampered-receipt.json --runner-name "你的名字" --runner-org "你的机构"

应当先看到 `valid`、再看到 `invalid`。若看到别的结果，那个不一致对我们比一致更有价值——照样寄回来。

**如果你收到了一枚挑战文件。** 邀请函可能随附 `CHALLENGE-<id>.json`，而不只靠 zip 里的那一枚。两条命令都把它传进去：

    python verify.py --case cases/01-allow --out allow-receipt.json --runner-name "你的名字" --runner-org "你的机构" --challenge CHALLENGE-<id>.json

挑战值是公开的；它固定的是「这个值在你的运行之前就已经存在」。每一枚已发出的挑战在每个案例上只兑换一次计数运行，所以两份邀请不会共用同一个值——发了哪几枚、花掉了哪几枚，见 `docs/CHALLENGE-LEDGER.md`。

**我们不请你做什么。** 不要为我们背书、不要签合规声明、不要采纳这个格式。我们要的只是**一条命令的输出**和**一张写着你名字的回执**。

## 为什么这个包不需要装我们的东西

zip 里的 `verify.py` **不 import 本仓任何代码**：JCS 规范化、SHA-256、Ed25519 验签，全部用 Python 标准库加一个声明依赖（`cryptography`）重写。它检查的是：收据去掉签名后的规范字节是否等于随包的签名输入、这些字节的摘要、以及其上的签名。它**不检查**收据对 request/response 侧文件声明的摘要——那需要整个语料，包里的 README 直接写明这一点，不假装覆盖。

## 怎么寄回

把回执放进 `docs/independent-runs/<你的名字>-<案例>.json` 提一个 PR，或直接邮件。槽位校验器只在六种情况收下：写了 runner 名字、`attestation` 为 `self-declared`、案例是我们发过的、判决与该案例的 `expected.json` 一致、写明回执是对着哪一版包做的（`bundle.manifest_sha256`）、并回显一枚出现在 `docs/independent-run-challenges.json` 里的挑战（`challenge.sha256` 加该案例派生的 nonce，每枚挑战每案例只计一次）、写清自己什么时候跑的（`runner.run_at_utc`，由 `verify.py` 写入，不早于挑战的发出日期，也不晚于这份文件被登记为「已到达」的日期，见 `docs/ARRIVALS.md`）；**我们自己干跑出来的回执、没人发出过的值、照模板抄出来的、日期早于挑战存在的、声称的运行晚于它落地那天的、以及同一张回执的第二份拷贝，都会被拒收**。回执被计下时，槽位记两个等待：发出到运行多久、运行到寄回多久。后一个由**收件人**落笔，不是文件自己写的——跑的人改自己的回执也缩短不了它。

收下只代表「形状对、判决一致」，**不代表我们核实了你这个人**。这个目录里的东西一律发布为 `accepted_self_declared`；站位页上的 `independent_party_runs` 只在**真人**（而不是我们写的文件）把椅子填上时才变。

## 二十分钟换到什么

没有要买的、没有要采纳的：你的名字挂在一个你自己验过的判决上，以及我们站位页上一行原本写 0 的数字。
