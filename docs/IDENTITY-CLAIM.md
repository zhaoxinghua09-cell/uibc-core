# What this seal says about people

**not verified: the key is self-declared**

| field | value | evidence | why |
|---|---|---|---|
| key_id | `0fa5672541e856330078ba3b41a1c4d14cf432d8ec123092f68b1595fac99fad` | self-signed | the key_id sits next to the key it names, in the same file |
| key_fingerprint | `f7433c2d8f158c81` | self-signed | computed from the public key in the seal |
| agent_id | `uibc-release` | declared | a string in identity.json, signed by nobody |
| owner | `self` | declared | a string in identity.json, signed by nobody |
| agent_type | `SERVICE` | declared | a string in identity.json, signed by nobody |

## The one sentence a reader may repeat

> These bytes were signed by the key with fingerprint f7433c2d8f158c81. Nothing in this package says who holds that key.

## What would move a field up a level

- `witnessed-by-ca`: a certificate authority signs a statement binding this key to a repository or a workflow (that is what a Fulcio certificate does).
- `self-signed`: the key signs a statement about itself. It proves the key exists and can sign; it proves nothing about the holder.
- `declared`: a string. Editing `identity.json` changes it; nobody countersigns.

This package is at `declared` for every identity field and cannot reach `publisher_verified` until a witness exists.
