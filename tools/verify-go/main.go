// A third-language check of the same two cases, written from the bytes alone.
//
// What it does: rebuild the canonical form of the receipt without its signature,
// compare it with the shipped signing input, hash that input, and verify the
// Ed25519 signature over it with the shipped public key. Nothing here reads
// uibc-core; the only inputs are the four files in the case directory.
//
// What it does not do: numbers are treated as integers only, because the two
// cases ship integers. A receipt carrying 1.5 or 1e9 would need RFC 8785
// shortest-round-trip formatting, and this check would rather say so than guess.
//
// Usage: go run ./tools/verify-go --case docs/outsider-bundle/cases/01-allow
package main

import (
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
)

func fail(format string, args ...any) {
	fmt.Fprintf(os.Stderr, format+"\n", args...)
	os.Exit(2)
}

func readFirst(dir string, names ...string) string {
	for _, pattern := range names {
		matches, err := filepath.Glob(filepath.Join(dir, pattern))
		if err != nil {
			fail("glob %s: %v", pattern, err)
		}
		if len(matches) > 0 {
			return matches[0]
		}
	}
	fail("case %s is missing one of %v", dir, names)
	return ""
}

// canonical renders a decoded JSON value the way RFC 8785 orders and escapes it,
// for the forms these cases contain: objects, arrays, strings, booleans, null and
// integers.
func canonical(value any, out *strings.Builder) {
	switch v := value.(type) {
	case map[string]any:
		keys := make([]string, 0, len(v))
		for key := range v {
			keys = append(keys, key)
		}
		sort.Strings(keys)
		out.WriteString("{")
		for i, key := range keys {
			if i > 0 {
				out.WriteString(",")
			}
			writeString(out, key)
			out.WriteString(":")
			canonical(v[key], out)
		}
		out.WriteString("}")
	case []any:
		out.WriteString("[")
		for i, item := range v {
			if i > 0 {
				out.WriteString(",")
			}
			canonical(item, out)
		}
		out.WriteString("]")
	case string:
		writeString(out, v)
	case json.Number:
		text := v.String()
		if strings.ContainsAny(text, ".eE") {
			// 1 and 1.0 are the same number to RFC 8785; the shipped receipts carry
			// integral values written as floats, so render them as integers.
			f, err := strconv.ParseFloat(text, 64)
			if err != nil || f != math.Trunc(f) {
				fail("number %q is not integral; RFC 8785 shortest formatting is not implemented here", text)
			}
			text = strconv.FormatInt(int64(f), 10)
		}
		out.WriteString(text)
	case bool:
		if v {
			out.WriteString("true")
		} else {
			out.WriteString("false")
		}
	case nil:
		out.WriteString("null")
	default:
		fail("unexpected JSON type %T", v)
	}
}

func writeString(out *strings.Builder, s string) {
	encoded, err := json.Marshal(s)
	if err != nil {
		fail("encode string: %v", err)
	}
	out.WriteString(string(encoded))
}

func main() {
	caseDir := flag.String("case", "", "directory holding receipt, signing input, public key and signature")
	flag.Parse()
	if *caseDir == "" {
		fail("--case is required")
	}
	receiptPath := readFirst(*caseDir, "receipt*.json")
	signingPath := readFirst(*caseDir, "signing-input*.jcs")
	keyPath := readFirst(*caseDir, "public-key.b64")
	sigPath := readFirst(*caseDir, "signature*.sig")

	raw, err := os.ReadFile(receiptPath)
	if err != nil {
		fail("read receipt: %v", err)
	}
	decoder := json.NewDecoder(strings.NewReader(string(raw)))
	decoder.UseNumber()
	var receipt map[string]any
	if err := decoder.Decode(&receipt); err != nil {
		fail("parse receipt: %v", err)
	}
	body := map[string]any{}
	for key, value := range receipt {
		if key != "signature" {
			body[key] = value
		}
	}
	var builder strings.Builder
	canonical(body, &builder)
	rebuilt := []byte(builder.String())

	shipped, err := os.ReadFile(signingPath)
	if err != nil {
		fail("read signing input: %v", err)
	}
	digest := sha256.Sum256(shipped)
	sig, err := os.ReadFile(sigPath)
	if err != nil {
		fail("read signature: %v", err)
	}
	keyText, err := os.ReadFile(keyPath)
	if err != nil {
		fail("read public key: %v", err)
	}
	keyBytes, err := base64.StdEncoding.DecodeString(strings.TrimSpace(string(keyText)))
	if err != nil {
		fail("decode public key: %v", err)
	}
	if len(keyBytes) != ed25519.PublicKeySize {
		fail("public key is %d bytes, want %d", len(keyBytes), ed25519.PublicKeySize)
	}
	if len(sig) != ed25519.SignatureSize {
		fail("signature is %d bytes, want %d", len(sig), ed25519.SignatureSize)
	}

	equal := string(rebuilt) == string(shipped)
	var signatureOK bool
	if len(shipped) > 0 {
		signatureOK = ed25519.Verify(ed25519.PublicKey(keyBytes), shipped, sig)
	}
	verdict := "invalid"
	if equal && signatureOK {
		verdict = "valid"
	}
	result := map[string]any{
		"verdict": verdict,
		"checks": map[string]any{
			"canonical_matches_shipped_signing_input": equal,
			"sha256_signing_input":                    hex.EncodeToString(digest[:]),
			"signature_valid":                         signatureOK,
			"lang":                                    "go",
			"numbers":                                 "integers only (the cases ship integers)",
		},
	}
	out, _ := json.MarshalIndent(result, "", "  ")
	fmt.Println(string(out))
	if verdict != "valid" {
		os.Exit(1)
	}
}
