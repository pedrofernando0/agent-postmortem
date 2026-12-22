#!/usr/bin/env python3
"""Shared secret/PII patterns for the redactor (02) and privacy_audit.py.

Stdlib only. Detection helpers never return matched text, only rule names.
"""
from __future__ import annotations

import re
from collections import Counter

# --- API keys / tokens (order matters: most specific first) ---
API_KEY_PATTERNS = [
    ("api_key_pem", re.compile(r"-----BEGIN(?: [A-Z][A-Z ]*)?PRIVATE KEY-----")),
    ("api_key_sk_ant", re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}")),
    ("api_key_sk_live", re.compile(r"sk_live_[A-Za-z0-9_-]{8,}")),
    ("api_key_sk_test", re.compile(r"sk_test_[A-Za-z0-9_-]{8,}")),
    ("api_key_sk", re.compile(r"sk-[A-Za-z0-9_-]{8,}")),
    ("api_key_google", re.compile(r"AIza[A-Za-z0-9_-]{8,}")),
    ("api_key_github_pat", re.compile(r"github_pat_[A-Za-z0-9_]{8,}")),
    ("api_key_github", re.compile(r"gh[pousr]_[A-Za-z0-9]{8,}")),
    ("aws_access_key", re.compile(r"AKIA[A-Z0-9]{12,}")),
    ("api_key_slack", re.compile(r"xox[baprs]-[A-Za-z0-9-]{8,}")),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}")),
]

PRIVATE_KEY_BLOCK = re.compile(
    r"-----BEGIN(?: [A-Z][A-Z ]*)?PRIVATE KEY-----.*?-----END(?: [A-Z][A-Z ]*)?PRIVATE KEY-----",
    re.DOTALL,
)
PRIVATE_KEY_HEADER = API_KEY_PATTERNS[0][1]

KV_SECRET_PATTERN = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?key|db[_-]?password|password|passwd|pwd|token|secret|authorization|cookie)\b"
    r"(\s*[:=]\s*)(?![{\[])(\"[^\"]+\"|'[^']+'|[^\s\"',;\]]+)"
)
KV_SECRET_DETECT = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?key|db[_-]?password|password|passwd|pwd|token|secret|authorization|cookie)\s*[:=]\s*(?![{])\S{3,}"
)

JWT_PATTERN = re.compile(r"eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")

EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org", "users.noreply.github.com")

CPF_FORMATTED = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
CPF_RAW_LABELED = re.compile(r"(?i)\b(cpf\s*[:=#]?\s*)\d{11}\b")
CPF_RAW_DETECT = re.compile(r"(?i)\bcpf\s*[:=#]?\s*\d{11}\b")

SSN_PATTERN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")

PHONE_PATTERNS = [
    re.compile(r"\+\d{1,3}[\s.-]?\(?\d{2,3}\)?[\s.-]?\d{3,5}[\s.-]?\d{4}\b"),
    re.compile(r"\(\d{2}\)\s*9?\d{4}-\d{4}\b"),
    re.compile(r"\b\d{3}[\s.-]\d{3}[\s.-]\d{4}\b"),
    re.compile(r"\b\d{2}\s+9?\d{4}-\d{4}\b"),
]

BASE64_IMAGE_PATTERN = re.compile(r"data:image/[A-Za-z0-9.+-]+;base64,[A-Za-z0-9+/=]+")

HOME_UNIX_PATTERN = re.compile(r"(/home/|/Users/)([A-Za-z][A-Za-z0-9_.\-]*)")
HOME_WIN_PATTERN = re.compile(r"([Cc]:\\Users\\)([A-Za-z][A-Za-z0-9_.\-]*)")
HOME_DETECT = re.compile(r"(?:/home/|/Users/|[Cc]:\\Users\\)([A-Za-z][A-Za-z0-9_.\-]*)")

# Placeholder usernames tolerated by privacy_audit only in tests/docs/examples
# contexts (see privacy_audit.py); real names are always hits.
ALLOWED_HOME_USERS = {"user", "dev", "alice", "bob", "example"}
ALWAYS_ALLOWED_HOME_USERS = {"user", "dev"}


def is_allowed_email(email: str) -> bool:
    domain = email.rsplit("@", 1)[-1].lower()
    return (
        domain in ALLOWED_EMAIL_DOMAINS
        or domain.endswith(".example.com")
        or domain.endswith(".example.org")
    )


def detect_line(line: str, allow_placeholder_home: bool = False) -> list[str]:
    """Return rule names hit on one line. Never returns matched text."""
    rules: list[str] = []
    for name, pattern in API_KEY_PATTERNS:
        if pattern.search(line):
            rules.append(name)
    if JWT_PATTERN.search(line):
        rules.append("jwt")
    if KV_SECRET_DETECT.search(line):
        # Avoid double-counting Bearer (already api_keys) when the kv key is
        # authorization with a Bearer value: still a hit, keep it simple.
        if "kv_secret" not in rules:
            rules.append("kv_secret")
    if CPF_FORMATTED.search(line) or CPF_RAW_DETECT.search(line):
        rules.append("cpf_br")
    if SSN_PATTERN.search(line):
        rules.append("ssn_us")
    for pat in PHONE_PATTERNS:
        if pat.search(line):
            rules.append("phone_number")
            break
    if BASE64_IMAGE_PATTERN.search(line):
        rules.append("base64_image")
    for m in EMAIL_PATTERN.finditer(line):
        if not is_allowed_email(m.group(0)):
            rules.append("email")
            break
    for m in HOME_DETECT.finditer(line):
        user = m.group(1)
        if user in ALWAYS_ALLOWED_HOME_USERS:
            continue
        if allow_placeholder_home and user in ALLOWED_HOME_USERS:
            continue
        rules.append("home_path")
        break
    return rules


class SecretRedactor:
    def __init__(self, flags: dict | None = None):
        self.flags = flags or {}
        self.counts: Counter = Counter()

    def enabled(self, key: str) -> bool:
        return bool(self.flags.get(key, True))

    def _sub(self, pattern, repl, text: str, key: str) -> str:
        if not self.enabled(key):
            return text
        text, n = pattern.subn(repl, text)
        if n:
            self.counts[key] += n
        return text

    def redact(self, text: str) -> str:
        if self.enabled("base64_images"):
            text = self._sub(BASE64_IMAGE_PATTERN, "[REDACTED_BASE64_IMAGE]", text, "base64_images")
        # JWT before api_keys/KV so a JWT token value counts as jwt.
        text = self._sub(JWT_PATTERN, "[REDACTED_JWT]", text, "jwts")
        if self.enabled("api_keys"):
            # Whole PEM blocks first, then lone headers.
            text, n = PRIVATE_KEY_BLOCK.subn("[REDACTED_PRIVATE_KEY]", text)
            if n:
                self.counts["api_keys"] += n
            text, n = PRIVATE_KEY_HEADER.subn("[REDACTED_PRIVATE_KEY]", text)
            if n:
                self.counts["api_keys"] += n
            for _name, pat in API_KEY_PATTERNS[1:]:
                text, n = pat.subn("[REDACTED_API_KEY]", text)
                if n:
                    self.counts["api_keys"] += n
            text, n = KV_SECRET_PATTERN.subn(r"\1\2[REDACTED]", text)
            if n:
                self.counts["api_keys"] += n
        if self.enabled("emails"):
            def _email_repl(m: re.Match) -> str:
                if is_allowed_email(m.group(0)):
                    return m.group(0)
                self.counts["emails"] += 1
                return "[REDACTED_EMAIL]"

            text = EMAIL_PATTERN.sub(_email_repl, text)
        if self.enabled("cpf_br"):
            text = self._sub(CPF_FORMATTED, "[REDACTED_CPF]", text, "cpf_br")
            text, n = CPF_RAW_LABELED.subn(r"\1[REDACTED_CPF]", text)
            if n:
                self.counts["cpf_br"] += n
        text = self._sub(SSN_PATTERN, "[REDACTED_SSN]", text, "ssn_us")
        if self.enabled("phone_numbers"):
            for pat in PHONE_PATTERNS:
                text, n = pat.subn("[REDACTED_PHONE]", text)
                if n:
                    self.counts["phone_numbers"] += n
        if self.enabled("home_paths"):
            text, n = HOME_UNIX_PATTERN.subn(r"\1[USER]", text)
            if n:
                self.counts["home_paths"] += n
            text, n = HOME_WIN_PATTERN.subn(r"\1[USER]", text)
            if n:
                self.counts["home_paths"] += n
        return text


# Backwards-friendly alias
Redactor = SecretRedactor
