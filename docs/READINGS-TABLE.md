# Every axis, one page

Each row is looked up in the file it came from when this page is built. A row counts as *checked* only when both sides resolve to the recorded value.

| axis | ours | theirs | who is ahead | checked |
|---|---|---|---|---|
| release page installable | not installable (9 assets, 0 wheel, 0 sdist) | sigstore / c2pa / in-toto all ship a wheel and an sdist | theirs | no |
| PyPI provenance present | 0 of 2 files attested | sigstore 2 of 2 attested | theirs | yes |
| attestation binds the bytes | no subject to compare | sigstore wheel binds | theirs | yes |
| verified by the ecosystem's own verifier | nothing to verify | sigstore bundle accepted against the trust root | theirs | yes |
| two machines, same seal | agree on all eight fields (Linux 3.12 / Windows 3.13) | no published cross-OS reading of their own seal | UNVERIFIED-COMPARISON | no |
| one changed byte, six mutants | 6 of 6 rejected | sigstore 6 of 6 rejected | tie | yes |
| refuses with the network gone | refuses offline | sigstore cannot judge offline (TUFError) | ours | yes |
| identity witness | publisher not verified; owner is a declared string | identity field is load-bearing (wrong repo fails) | theirs | yes |
| rebuild the same bytes | Linux 3.12 + Windows 3.13, same commit: wheel and sdist identical only after canonicalising header metadata (CR in dist-info, timestamps, uid/mode) | no competitor reading: we did not build sigstore/c2pa/in-toto from source | no-comparison | no |

## The tally

- **ours**: 1
- **theirs**: 5
- **tie**: 1
- **no-comparison**: 1
- **UNVERIFIED-COMPARISON**: 1

Tally as a map, not a score - ahead-of-us 5, ahead-of-them 1, tie 1, unverified 1, no-second-reading 1.

Rows marked `no` are quoted from a reading that is not in this repository (a competitor's release page, a machine we do not own). They are shown so the gap is visible, and they are not counted as wins.

## Where we are ahead, and by how little

One axis: `offline refusal`. On a machine with no network our verifier still says which byte changed; theirs dies in TUF. That is self-containedness, not strength.

## Where they are ahead

- provenance: 0 of our files carry an attestation; sigstore 2 of 2, c2pa 8 of 8
- binding: our packages have no subject to compare; theirs name the exact file
- independent verification: their bundles verify against a trust root; ours have nothing to verify
- identity: their publisher is CA-witnessed and load-bearing; ours is a string
- installable from the release page: they ship wheels, we do not

## Reproduce

- `release page installable` - python3 tools/release_assets.py --repo <owner/name> --tag <tag> --write   (readings for the three competitors are in docs/RELEASE-ASSETS.md)
- `PyPI provenance present` - python3 tools/pypi_provenance.py --project uibc-core --version 0.5.8
- `attestation binds the bytes` - python3 tools/provenance_binds.py --project sigstore --version 4.6.0
- `verified by the ecosystem's own verifier` - python3 tools/ecosystem_verify.py --project sigstore --version 4.6.0
- `two machines, same seal` - python3 tools/compare_readings.py --a <linux-reading.json> --b <windows-reading.json>
- `one changed byte, six mutants` - python3 tools/tamper_matrix.py --artifact <file> --verify <cmd> --write   (per ecosystem; compare: docs/TAMPER-ACROSS-ECOSYSTEMS.md)
- `refuses with the network gone` - python3 tools/offline_probe.py --spec docs/offline-refusal-spec.json
- `identity witness` - python3 tools/identity_witness.py --spec docs/identity-witness-spec.json
- `rebuild the same bytes` - python3 tools/repro_build.py --compare <linux-dir> <windows-dir> --normalize --write

## What this page does not say

- It does not say our checks are weaker than theirs on bytes: on a modified artefact both sides refuse every mutant we tried.
- It does not rank the products. It ranks the evidence we can show, which is a narrower and less flattering thing.
- It cannot be refreshed by editing it: change a reading, rebuild, and any row whose number moved fails the build with the file and the pointer named.

## Three things waiting on a human

- **0.5.9 是否发布** - wheel 354,855 B、sdist 已在本地构建；tag、release、twine 三步未做（公开且不可逆；发布后 PyPI 0.5.8 将成为历史版本）
- **PR #636 是否合并** - 301 个提交、必需检查 trusted-verify 设计内红（合并即把 12 轮读数带入 main；不合并则 main 读者看不到）
- **身份绑定走哪条路** - owner=self 只是字符串，没有任何见证（三条路都要对外承诺一个身份：Sigstore/Fulcio、DNS 或仓库公告、人工副署）
