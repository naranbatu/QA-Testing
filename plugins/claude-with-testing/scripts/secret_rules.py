"""Shared secret / PII detection rules for QA scans.

Every finding is masked (first 4 chars + "****"); raw values never leave this module.
"""
import re

SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}


def luhn_ok(digits):
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


_NOT_A_PASSWORD = {"true", "false", "null", "none", "undefined", "nil", "yes", "no", "0", "1",
                   "***", "****", "*****", "<redacted>", "redacted", "hidden"}


def _is_password_value(match):
    value = re.split(r"[:=]", match, maxsplit=1)[1].strip().strip('"').strip()
    return value.lower() not in _NOT_A_PASSWORD


def _is_card(value):
    digits = re.sub(r"\D", "", value)
    return 13 <= len(digits) <= 19 and len(set(digits)) > 1 and luhn_ok(digits)


# (id, severity, kind, pattern, validator). Order matters: on overlapping matches
# the earlier rule wins.
RULES = [
    ("private-key", "critical", "secret",
     re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"), None),
    ("jwt", "high", "secret",
     re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), None),
    ("bearer-token", "high", "secret",
     re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]{16,}=*"), None),
    ("aws-access-key", "high", "secret", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), None),
    ("google-api-key", "high", "secret", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b"), None),
    ("password", "high", "pii",
     re.compile(r"(?i)\"?\b(?:password|passwd|pwd)\b\"?\s*[:=]\s*\"?[^\s\",};]{3,}"), _is_password_value),
    ("otp", "high", "pii",
     re.compile(r"(?i)\b(?:otp|verification code|pin)\b\D{0,10}\d{4,6}\b"), None),
    ("card-number", "high", "pii", re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"), _is_card),
    ("email", "medium", "pii",
     re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), None),
    ("mn-phone", "medium", "pii", re.compile(r"(?<!\d)(?:\+?976[ -]?)?[6-9]\d{7}(?!\d)"), None),
]


def mask(value):
    return value[:4] + "****"


def scan_line(line, kinds=("secret", "pii")):
    """Return [(start, rule_id, severity, masked)] for one line, overlap-free."""
    taken = []
    hits = []
    for rule_id, severity, kind, pattern, validator in RULES:
        if kind not in kinds:
            continue
        for m in pattern.finditer(line):
            if validator and not validator(m.group(0)):
                continue
            start, end = m.span()
            if any(start < e and s < end for s, e in taken):
                continue
            taken.append((start, end))
            hits.append((start, rule_id, severity, mask(m.group(0))))
    hits.sort()
    return hits


def scan_text(text, kinds=("secret", "pii")):
    findings = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for _, rule_id, severity, masked in scan_line(line, kinds):
            findings.append({
                "rule": rule_id,
                "severity": severity,
                "line_no": line_no,
                "masked_sample": masked,
            })
    return findings
