"""Secret-redaction pass.

A best-effort, deterministic scrubber that strips common credential shapes from
text *before* it is emitted in a context pack. It is intentionally conservative
about false positives on structure (assignment-style matches require a
key-ish left-hand side) while covering the high-value, unambiguous token
formats (private keys, provider tokens) outright.

Redaction replaces the secret span with ``[REDACTED:<kind>]`` and records a
:class:`RedactionFinding` (kind + line, never the secret itself).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Tuple


@dataclass(frozen=True)
class RedactionFinding:
    kind: str
    line: int  # 1-based line number of the match start


# Each rule: (kind, compiled regex). The whole match is replaced by the
# placeholder unless the pattern captures group 'secret', in which case only
# that group is replaced (keeps assignment keys readable).
_RULES: List[Tuple[str, "re.Pattern[str]"]] = [
    (
        "private_key",
        re.compile(
            r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----"
            r".*?-----END (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----",
            re.DOTALL,
        ),
    ),
    ("aws_access_key_id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,255}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("stripe_key", re.compile(r"\b[rs]k_(?:live|test)_[0-9A-Za-z]{16,}\b")),
    ("slack_webhook", re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/]+")),
    ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{20,}\b")),
    (
        "jwt",
        re.compile(r"\beyJ[A-Za-z0-9_\-]{6,}\.[A-Za-z0-9_\-]{6,}\.[A-Za-z0-9_\-]{6,}\b"),
    ),
    (
        "basic_auth_url",
        re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.\-]*://[^\s:/@]+:(?P<secret>[^\s:/@]+)@"),
    ),
    (
        "assigned_secret",
        re.compile(
            r"(?i)\b(?:api[_-]?key|secret|token|passwd|password|access[_-]?key"
            r"|client[_-]?secret|auth[_-]?token|private[_-]?key)\b"
            r"\s*[:=]\s*['\"]?(?P<secret>[A-Za-z0-9_\-+/.=]{8,})['\"]?"
        ),
    ),
]


def _placeholder(kind: str) -> str:
    return f"[REDACTED:{kind}]"


def redact(text: str) -> Tuple[str, List[RedactionFinding]]:
    """Return ``(redacted_text, findings)``.

    Rules are applied in a fixed order. Redaction is idempotent: running it on
    already-redacted text produces no new findings (placeholders do not match
    any rule).
    """
    findings: List[RedactionFinding] = []
    result = text

    def line_of(offset: int, source: str) -> int:
        return source.count("\n", 0, offset) + 1

    for kind, pattern in _RULES:
        # Build the new string in one pass, tracking findings on the *original*
        # offsets for stable line numbers.
        out = []
        last = 0
        for m in pattern.finditer(result):
            if "secret" in m.groupdict() and m.group("secret") is not None:
                start, end = m.start("secret"), m.end("secret")
            else:
                start, end = m.start(), m.end()
            findings.append(RedactionFinding(kind=kind, line=line_of(start, result)))
            out.append(result[last:start])
            out.append(_placeholder(kind))
            last = end
        out.append(result[last:])
        result = "".join(out)

    findings.sort(key=lambda f: (f.line, f.kind))
    return result, findings


def has_secrets(text: str) -> bool:
    """Cheap boolean check -- True if any rule matches ``text``."""
    for _, pattern in _RULES:
        if pattern.search(text):
            return True
    return False
