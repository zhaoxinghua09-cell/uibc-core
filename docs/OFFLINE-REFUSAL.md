# Refusing with the network gone

Proxy variables pointed at a dead port; each row runs its own verifier twice, once on untouched bytes and once on a broken copy.

| subject | clean | broken | verdict |
|---|---|---|---|
| uibc-core 0.5.9, own seal | exit 0 | exit 1 | REFUSES_OFFLINE |
| sigstore 4.6.0, PEP 740 via pypi-attestations | exit 1 | exit 1 | CANNOT_JUDGE |
| c2pa-python 0.39.1, PEP 740 via pypi-attestations | exit 1 | exit 1 | CANNOT_JUDGE |

## What each verdict means

- **REFUSES_OFFLINE** - the clean run passed and the broken copy was refused with no network: the check can be carried to a machine that has none.
- **CANNOT_JUDGE** - the run died on infrastructure (TUF, proxy, DNS). That is not a refusal, and it is not a pass either; nothing is known about the bytes.
- **NOT_REFUSED** - the broken copy verified. That is the dangerous one.

Could not be judged offline: sigstore 4.6.0, PEP 740 via pypi-attestations, c2pa-python 0.39.1, PEP 740 via pypi-attestations.

## The limit of this reading

It says nothing about whether a check is *stronger*; a local check and a networked check with a transparency log are different instruments. It says only what a reader on a disconnected machine gets: a sentence, or an error.
