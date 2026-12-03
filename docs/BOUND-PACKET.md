# A receipt that travels inside the bytes it describes

Every packet this repository emits so far carries its digest **beside** the
archive: a `.sha256` file next to a zip, a root printed into a JSON receipt.
That is a real binding as long as the two travel together, and no binding at
all once they are separated — a reader handed only the zip has to be told which
digest belongs to it.

`uibc_core/bound_packet.py` puts the receipt **inside** the archive, as its last
member. C2PA calls the general arrangement a hard binding; for a zip the honest
version is narrower than that phrase suggests, and the module says which half
it can do.

## What is inside the receipt

- the ordered list of every other member: path, length, sha256;
- one digest over that ordered list (`packet_digest`), so inserting, dropping,
  renaming **or reordering** a member changes the value the receipt states;
- a free-form `meta`, and the schema name.

Members are written in the order given, with every timestamp fixed at
1980-01-01, so building the same members twice produces byte-identical
archives. A packet that depended on the clock could not be rebuilt by the
person checking it.

## What it cannot do

A member cannot hash itself into the same archive. The receipt covers every
member **except itself**, and anyone who replaces both a payload and the receipt
consistently produces a different packet with a different digest. That is why
the digest a publisher signs elsewhere still matters. What the bound receipt
buys is narrower and real:

- a reader holding only the zip can tell **whether** anything changed and
  **which member** changed, without being handed a separate manifest;
- a receiver who strips the receipt cannot pass the residue off as the packet;
- a member appended after the receipt is uncovered and is refused, which is
  why the receipt must be last.

## Numbers

```
python tools/run_bound_packet.py
bound-packet packets=4/4 edits_refused=8/8 wrong_verifiers_caught=3/3
```

Four packets (three members, one member, nested paths, binary payload). Eight
edits of the first packet, each refused: flip a payload byte (`sha256 differs,
payload.bin`), rename a member, drop a member, append a member after the receipt
(`member late.bin`), duplicate the receipt (`more than one receipt`), move the
receipt before a payload member, edit the receipt's own digest, reorder two
members.

Three wrong verifiers, each accepting at least one edit the real one refuses:

| wrong verifier | edits it accepts |
|---|---|
| compare member hashes but not order | rename, duplicate receipt, receipt early, edited digest, reorder |
| do not require the receipt last | receipt early, edited digest |
| skip the receipt's own digest | edited digest |

The first row is the one worth keeping in mind: hashing every member correctly
and ignoring their order accepts a packet whose cover sheet describes a
different arrangement. The digest over the ordered list is the only thing in
this design that makes order part of the binding.

---

# 一张装在它所描述字节里的回执

本仓此前的每个包，摘要都放在压缩包**旁边**：zip 旁一个 `.sha256`，或把根写进 JSON 回执。两者一起走时是真绑定，一旦分开就什么也不是——只拿到 zip 的读者，还得有人告诉他哪个摘要对应它。

`uibc_core/bound_packet.py` 把回执放进压缩包**内部**，作为最后一个成员。C2PA 把这类安排叫硬绑定；对 zip 而言，诚实的版本比这个说法窄，模块里写明了它能做哪一半。

## 回执里有什么

- 其余每个成员的有序清单：路径、长度、sha256；
- 一份覆盖这份有序清单的摘要（`packet_digest`），所以插入、删除、改名**或换序**都会改变回执写下的值；
- 自由 `meta` 与 schema 名。

成员按给定顺序写入，所有时间戳固定为 1980-01-01，因此同样成员构建两次得到逐字节相同的压缩包。依赖时钟的包，核它的人重建不出来。

## 它做不到什么

成员没法把自己哈希进同一个压缩包。回执覆盖除自己外的每个成员，所以有人把某个载荷**连同回执一起**一致地换掉，得到的是另一个包、另一个摘要。这就是发布方在别处签的摘要仍然必要的原因。绑定回执买到的是更窄但真实的三件事：

- 只拿 zip 的读者，不需另给清单就能知道**变没变**、以及**变的是哪个成员**；
- 剥掉回执的人，不能把剩下的东西当作这个包；
- 在回执之后追加的成员是没被覆盖的，会被拒——这正是回执必须最后的原因。

## 数字

见上：4 个包全部通过，8 种改动全部被拒，3 个错验证器各自至少接受一种真验证器拒掉的改动。其中第一行值得记住：把每个成员的哈希都算对、但忽略顺序的验证器，会接受一张「封面写的是另一种排列」的包。覆盖有序清单的那份摘要，是这个设计里唯一让顺序进入绑定的东西。
