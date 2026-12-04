# Canonical Serialization — agent-receipts v0.1

## Overview

Receipts are serialized for signing using **RFC 8785 JSON Canonicalization Scheme (JCS)**.

## Rules

1. **UTF-8 encoding** throughout
2. **Object keys** sorted lexicographically by UTF-16 code unit value
3. **No insignificant whitespace** — no spaces, newlines, or tabs outside strings
4. **Numbers** in shortest exact decimal form per ECMA-404 §7
   - Integers below 10²¹ use integer notation (no decimal point)
   - No leading zeros
   - No trailing zeros after decimal point
   - Negative zero (`-0`) serialized as `0`
5. **String escapes** — only those required by JSON:
   - `\"` for quotation mark
   - `\\` for reverse solidus
   - `\b` for backspace (U+0008)
   - `\t` for tab (U+0009)
   - `\n` for newline (U+000A)
   - `\f` for form feed (U+000C)
   - `\r` for carriage return (U+000D)
   - `\uXXXX` for other control characters (U+0000–U+001F)
   - All other characters appear literally (no optional escapes)
6. **`undefined` values** — object keys whose value is `undefined` MUST be omitted from serialization

## Signing Payload Construction

The signing payload is constructed by:

1. Copying the receipt object, excluding the `sig` field
2. Adding `_sig_meta` with `key_id` and `alg` from the original `sig`
3. Applying JCS canonicalization to the resulting object
4. Encoding the canonical JSON string as UTF-8 bytes

```
signing_body = receipt - {sig} + {_sig_meta: {key_id, alg}}
payload_bytes = utf8_encode(jcs_canonicalize(signing_body))
```

## Determinism Requirement

Two conforming implementations given the same logical JSON value MUST produce byte-identical canonical output. This is verified by the conformance test vectors.
