"""Privacy, data classification and data sovereignty, as executable policy.

Why this module exists: the fourteenth order asks for seven privacy properties
and seven sovereignty properties. Written as prose, none of them can fail, so
none of them mean anything. This module turns the parts that *can* be decided
by code into objects with refusals, and leaves the parts that cannot - legal
applicability, third-party independence - explicitly undecided.

What is real here:

* `POLICY` states, per class, who may read it, where it may live, whether it may
  leave, how it may be logged and how long it is kept. `tools/data_policy_gate.py`
  refuses a policy table that leaves any of those blank, or that points at
  enforcement code which does not exist.
* `redact()` removes e-mail addresses, phone numbers, IPv4 addresses, 18-digit
  identity numbers and PEM private keys, and returns counts so a caller can log
  "3 redactions" instead of the values.
* `build_report()` accepts only the eight fields the order allows. A report
  cannot carry the raw input, because there is no parameter to put it in.
* `EvidenceStore` confines every read to one tenant directory and refuses
  traversal; `export()` emits a manifest of digests, never content.
* `RemoteVerifyRequest` has a closed field set; adding `raw_input` is refused
  rather than silently dropped, so an over-collecting caller finds out.

What is not here: no claim that a deployment is GDPR-compliant, no retention
scheduler, no encryption at rest. Those are named in `docs/PRIVACY.md` as
NOT DONE. A hash is not a substitute for the evidence itself, and this module
does not pretend otherwise - `build_report()` requires `proof_ref`, a pointer to
where the actual evidence lives under its own access rule.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field

CLASSES = ("D0", "D1", "D2", "D3", "D4")

POLICY_KEYS = ("access", "storage", "export", "verification", "logging", "retention")

EXPORT_VALUES = ("allowed", "approved", "forbidden")
VERIFICATION_VALUES = ("local", "local_or_remote_minimal", "local_only")
LOGGING_VALUES = ("full", "redacted", "digest_only", "forbidden")

STATUSES = ("PASS", "FAIL", "INCOMPLETE", "UNKNOWN")

REPORT_FIELDS = (
    "test_id",
    "object_version",
    "evidence_digest",
    "status",
    "rule",
    "proof_ref",
    "access",
    "retention",
)

REMOTE_FIELDS = (
    "test_id",
    "object_version",
    "evidence_digest",
    "status",
    "rule",
    "retention",
)

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class Refused(Exception):
    """The operation is not permitted by policy. Never downgraded to a warning."""


class AccessDenied(Refused):
    """A read or write left the tenant's own directory, or the grant is missing."""


# --- classification -------------------------------------------------------

_D4_MARKERS = (
    "-----BEGIN PRIVATE KEY-----",
    "-----BEGIN RSA PRIVATE KEY-----",
    "-----BEGIN OPENSSH PRIVATE KEY-----",
    "-----BEGIN EC PRIVATE KEY-----",
)
_D3_PATTERNS = (
    re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
    re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
)


_RESERVED_EMAIL_DOMAINS = (
    "example.com",
    "example.org",
    "example.net",
    "example.invalid",
    ".test",
    ".invalid",
    ".localhost",
)
_AUTOMATION_LOCALPARTS = ("git", "noreply", "no-reply", "support", "scitt", "author", "editor", "root")
_DOCUMENTATION_IPS = ("1.1.1.1", "8.8.8.8", "9.9.9.9", "93.184.216.34")
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_ID = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
_HEX = set("0123456789abcdefABCDEF")


def _in_hex_run(text: str, start: int, end: int) -> bool:
    """True when the span sits inside a longer hexadecimal token.

    A digest read off a transcript contains plenty of 11-digit and 18-digit
    substrings. Counting those as phone numbers or identity numbers is how a
    scanner produces a finding that means nothing.
    """
    before = text[start - 1] if start > 0 else ""
    after = text[end] if end < len(text) else ""
    if before in _HEX or after in _HEX:
        return True
    return False


def _id_checksum_ok(value: str) -> bool:
    """Is this 18-character number consistent under MOD 11-2?

    The arithmetic lives in `uibc_core.id_code_cn`, and it is called from here
    rather than copied: the scanner and the reader must agree about which
    numbers are checksum-valid, or a file this build calls "valid" and the
    scanner calls "not valid" would disagree about the same string.
    """
    if len(value) != 18 or not value[:17].isdigit():
        return False
    from .id_code_cn import check_char
    return check_char(value[:17]) == value[17].upper()


def _ip_is_documentation(value: str) -> bool:
    if value in _DOCUMENTATION_IPS or value.startswith("0."):
        return True
    if value.startswith("127.") or value.startswith("10.") or value.startswith("192.168."):
        return True
    if value.startswith("172.") and 16 <= int(value.split(".")[1] or 0) <= 31:
        return True
    for prefix in ("192.0.2.", "198.51.100.", "203.0.113.", "1.3.6.1"):
        if value.startswith(prefix):
            return True
    return False


def personal_data_hits(text: str, declared: set[str] | None = None) -> list[tuple[str, str, str]]:
    """Every personal-data-shaped span, with a disposition.

    `placeholder` means the span is a reserved, documentation or test value:
    `example.org` addresses, digest substrings, checksum-invalid identity
    numbers. `declared` means the span is on the published-identity list, i.e.
    the operator published it on purpose and the policy row says so.
    `unresolved` means it looks like real personal data and needs a human.
    Only `unresolved` counts as a finding.

    A bare IPv4 address is **not** treated as personal data here. An address in
    a document is technical run data (D1) unless it is tied to a natural person,
    which this scanner cannot decide; calling every dotted quad "sensitive"
    turns a 4.1.1.1 object identifier into a finding and teaches the reader to
    ignore the output.
    """
    declared = declared or set()
    hits: list[tuple[str, str, str]] = []
    for match in _EMAIL.finditer(text):
        value = match.group(0)
        domain = value.split("@", 1)[1].lower()
        local = value.split("@", 1)[0].lower()
        if value.lower() in declared:
            hits.append(("email", value, "declared"))
        elif domain.startswith("example.") or domain.endswith(_RESERVED_EMAIL_DOMAINS) or local in _AUTOMATION_LOCALPARTS:
            hits.append(("email", value, "placeholder"))
        else:
            hits.append(("email", value, "unresolved"))
    for match in _PHONE.finditer(text):
        value = match.group(0)
        if value in declared:
            hits.append(("phone", value, "declared"))
        elif _in_hex_run(text, match.start(), match.end()):
            hits.append(("phone", value, "placeholder"))
        else:
            hits.append(("phone", value, "unresolved"))
    for match in _ID.finditer(text):
        value = match.group(0)
        embedded = _in_hex_run(text, match.start(), match.end())
        valid = _id_checksum_ok(value)
        hits.append(("id_number", value, "placeholder" if embedded or not valid else "unresolved"))
    return hits


def classify_text(text: str) -> str:
    """Smallest class that may hold this text. D4 beats D3 beats D0."""
    for marker in _D4_MARKERS:
        if marker in text:
            return "D4"
    if any(disposition == "unresolved" for _, _, disposition in personal_data_hits(text)):
        return "D3"
    return "D0"


def classify_path(path: str) -> str:
    """Path-shaped classification; content still decides when it is read."""
    lowered = path.replace("\\", "/").lower()
    if any(part in lowered for part in ("keys/", ".key", ".pem", "owner.key", "vault/")):
        return "D4"
    if "corpus/" in lowered or lowered.startswith("docs/") or "spec" in lowered:
        return "D0"
    if any(part in lowered for part in ("logs/", "state/", ".log")):
        return "D1"
    if any(part in lowered for part in ("evidence/", "tenants/", "runs/")):
        return "D2"
    return "D1"


# --- redaction ------------------------------------------------------------

_REDACTIONS = (
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("phone", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    ("id_number", re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")),
    ("ipv4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
)

_PEM = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
    re.DOTALL,
)


def redact(text: str) -> tuple[str, dict[str, int]]:
    """Replace sensitive spans with a digest tag; return counts per kind.

    The tag is a truncated SHA-256 of the span, so two log lines carrying the
    same address can still be correlated by a holder of the value, and nobody
    else can read it back.
    """
    counts: dict[str, int] = {}

    def tag(kind: str, span: str) -> str:
        digest = hashlib.sha256(span.encode("utf-8")).hexdigest()[:8]
        counts[kind] = counts.get(kind, 0) + 1
        return f"<{kind}:{digest}>"

    out, pem_hits = _PEM.subn(lambda m: tag("private_key", m.group(0)), text)
    for kind, pattern in _REDACTIONS:
        out = pattern.sub(lambda m, k=kind: tag(k, m.group(0)), out)
    return out, counts


# --- report shape ---------------------------------------------------------

def build_report(
    *,
    test_id: str,
    object_version: str,
    evidence_digest: str,
    status: str,
    rule: str,
    proof_ref: str,
    access: str,
    retention: str,
) -> dict:
    """Build a privacy-friendly report. There is no parameter for raw input."""
    if status not in STATUSES:
        raise Refused(f"status {status!r} is not one of {STATUSES}")
    if not _SHA256.match(evidence_digest):
        raise Refused("evidence_digest must be a sha256 hex digest")
    if access not in CLASSES:
        raise Refused(f"access must name a data class, got {access!r}")
    if not proof_ref:
        raise Refused(
            "proof_ref is required: a digest does not replace the evidence it summarises"
        )
    if not retention or retention.strip().lower() in ("", "unknown"):
        raise Refused("retention must be stated; 'unknown' is not a retention policy")
    return {
        "test_id": test_id,
        "object_version": object_version,
        "evidence_digest": evidence_digest,
        "status": status,
        "rule": rule,
        "proof_ref": proof_ref,
        "access": access,
        "retention": retention,
    }


def render_report(report: dict) -> str:
    extra = set(report) - set(REPORT_FIELDS)
    if extra:
        raise Refused(f"report carries fields the format does not allow: {sorted(extra)}")
    return json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)


# --- tenant-confined evidence store --------------------------------------

@dataclass
class EvidenceStore:
    """One directory per tenant. Reads resolve inside it and nowhere else."""

    root: str
    tenant: str
    grants: dict[str, set[str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.tenant or "/" in self.tenant or "\\" in self.tenant or self.tenant in (".", ".."):
            raise Refused(f"tenant id {self.tenant!r} must be a single directory name")
        self.tenant_dir = os.path.realpath(os.path.join(self.root, self.tenant))

    def _confine(self, name: str) -> str:
        if os.path.isabs(name):
            raise AccessDenied(f"absolute path refused: {name!r}")
        target = os.path.realpath(os.path.join(self.tenant_dir, name))
        if target != self.tenant_dir and not target.startswith(self.tenant_dir + os.sep):
            raise AccessDenied(f"path leaves the tenant directory: {name!r}")
        return target

    def put(self, name: str, payload: bytes, klass: str) -> str:
        if klass not in CLASSES:
            raise Refused(f"unknown class {klass!r}")
        target = self._confine(name)
        os.makedirs(os.path.dirname(target) or self.tenant_dir, exist_ok=True)
        with open(target, "wb") as handle:
            handle.write(payload)
        return hashlib.sha256(payload).hexdigest()

    def get(self, name: str) -> bytes:
        target = self._confine(name)
        if not os.path.exists(target):
            raise AccessDenied(f"no such object in tenant {self.tenant!r}: {name!r}")
        with open(target, "rb") as handle:
            return handle.read()

    def export(self, name: str, klass: str) -> dict:
        """Export a manifest, never the content. D4 never leaves at all."""
        if klass == "D4":
            raise AccessDenied("D4 key material is not exportable, by any grant")
        if klass in ("D2", "D3"):
            allowed = self.grants.get("export", set())
            if klass not in allowed:
                raise AccessDenied(f"export of {klass} requires an explicit grant")
        payload = self.get(name)
        return {
            "tenant": self.tenant,
            "object": name,
            "class": klass,
            "digest": hashlib.sha256(payload).hexdigest(),
            "bytes": len(payload),
            "content": "withheld",
        }


# --- remote verifier request ---------------------------------------------

@dataclass
class RemoteVerifyRequest:
    """Only the six fields a remote verifier needs; extra fields are refused."""

    values: dict = field(default_factory=dict)

    def set(self, key: str, value) -> None:
        if key not in REMOTE_FIELDS:
            raise Refused(
                f"{key!r} is not in the remote allow-list {REMOTE_FIELDS}; "
                "a remote verifier does not get the input, only the verdict shape"
            )
        self.values[key] = value

    def payload(self) -> dict:
        missing = [k for k in ("test_id", "object_version", "evidence_digest", "status") if k not in self.values]
        if missing:
            raise Refused(f"remote request is missing {missing}")
        digest = self.values["evidence_digest"]
        if not _SHA256.match(str(digest)):
            raise Refused("evidence_digest must be a sha256 hex digest")
        return dict(self.values)

    def size_bytes(self) -> int:
        return len(json.dumps(self.payload(), separators=(",", ":"), sort_keys=True).encode("utf-8"))


# --- policy table ---------------------------------------------------------

def load_policy(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        table = json.load(handle)
    return table


def policy_gaps(table: dict) -> list[str]:
    """Return every way the table fails the order's requirements. Empty is good."""
    gaps: list[str] = []
    classes = table.get("classes", {})
    for klass in CLASSES:
        entry = classes.get(klass)
        if not entry:
            gaps.append(f"{klass}: class is not defined")
            continue
        for key in POLICY_KEYS:
            value = entry.get(key)
            if not isinstance(value, str) or not value.strip():
                gaps.append(f"{klass}.{key}: blank")
        if entry.get("export") not in EXPORT_VALUES:
            gaps.append(f"{klass}.export: {entry.get('export')!r} is not one of {EXPORT_VALUES}")
        if entry.get("verification") not in VERIFICATION_VALUES:
            gaps.append(f"{klass}.verification: {entry.get('verification')!r} not in {VERIFICATION_VALUES}")
        if entry.get("logging") not in LOGGING_VALUES:
            gaps.append(f"{klass}.logging: {entry.get('logging')!r} not in {LOGGING_VALUES}")
        if not entry.get("enforced_by"):
            gaps.append(f"{klass}.enforced_by: no code pointer, so the claim cannot be checked")
    if classes.get("D3", {}).get("export") == "allowed":
        gaps.append("D3.export: sensitive personal data cannot leave without approval")
    if classes.get("D4", {}).get("export") != "forbidden":
        gaps.append("D4.export: key material must be forbidden, not merely approved")
    if classes.get("D4", {}).get("logging") not in ("digest_only", "forbidden"):
        gaps.append("D4.logging: key material may never be logged in full or redacted form")
    if table.get("official_cloud_required") is not False:
        gaps.append("official_cloud_required: local and offline verification must not need the official cloud")
    return gaps