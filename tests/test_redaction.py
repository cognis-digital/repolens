"""Tests for the secret-redaction pass."""

import pytest

from repolens.redaction import RedactionFinding, has_secrets, redact

SECRETS = [
    ("aws_access_key_id", "AKIAIOSFODNN7EXAMPLE"),
    ("aws_access_key_id", "ASIAIOSFODNN7EXAMPLE"),
    ("github_token", "ghp_" + "a" * 36),
    ("github_token", "gho_" + "b" * 40),
    ("slack_token", "xoxb-" + "1234567890abcdef"),
    ("google_api_key", "AIza" + "B" * 35),
    ("stripe_key", "sk_live_" + "abcd1234efgh5678"),
    ("stripe_key", "rk_test_" + "abcd1234efgh5678"),
    ("jwt", "eyJhbGciOi.eyJzdWIiOi.SflKxwRJSM"),
]


@pytest.mark.parametrize("kind,secret", SECRETS)
def test_secret_is_removed(kind, secret):
    text = f"value = {secret}\n"
    red, findings = redact(text)
    assert secret not in red
    assert any(f.kind == kind for f in findings)


@pytest.mark.parametrize("kind,secret", SECRETS)
def test_has_secrets_true(kind, secret):
    assert has_secrets(f"x = {secret}")


@pytest.mark.parametrize("kind,secret", SECRETS)
def test_placeholder_inserted(kind, secret):
    red, _ = redact(f"x = {secret}")
    assert "[REDACTED:" in red


def test_private_key_block_redacted():
    key = (
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "MIIE line one\nMIIE line two\n"
        "-----END RSA PRIVATE KEY-----"
    )
    red, findings = redact(f"key:\n{key}\nend")
    assert "MIIE" not in red
    assert any(f.kind == "private_key" for f in findings)
    assert red.startswith("key:")
    assert red.rstrip().endswith("end")


@pytest.mark.parametrize(
    "assignment",
    [
        'password = "supersecret123"',
        "api_key: abcdef123456",
        "SECRET='longenoughsecret'",
        "auth_token = tok_abcdef123456",
        "client_secret = 0123456789abcdef",
    ],
)
def test_assigned_secret_redacted(assignment):
    red, findings = redact(assignment)
    assert findings
    assert "[REDACTED:assigned_secret]" in red


def test_basic_auth_url_password_redacted():
    red, findings = redact("db = postgres://user:hunter2pass@host/db")
    assert "hunter2pass" not in red
    assert "user" in red  # username preserved
    assert any(f.kind == "basic_auth_url" for f in findings)


def test_bearer_token_redacted():
    red, findings = redact("Authorization: Bearer abcdefghij1234567890XYZ")
    assert "abcdefghij1234567890XYZ" not in red
    assert any(f.kind == "bearer_token" for f in findings)


def test_slack_webhook_redacted():
    red, findings = redact("hook = https://hooks.slack.com/services/T00/B00/xxxYYYzzz")
    assert "xxxYYYzzz" not in red


@pytest.mark.parametrize(
    "clean",
    [
        "",
        "just some regular code\n",
        "def foo():\n    return 1\n",
        "x = 5\ny = 10\n",
        "# a comment about api usage\n",
        "short = 'ab'\n",
        "name = 'chris'\n",
    ],
)
def test_clean_text_untouched(clean):
    red, findings = redact(clean)
    assert red == clean
    assert findings == []
    assert not has_secrets(clean)


def test_idempotent():
    text = "key = AKIAIOSFODNN7EXAMPLE\ntoken = ghp_" + "z" * 36
    once, _ = redact(text)
    twice, findings2 = redact(once)
    assert once == twice
    assert findings2 == []


def test_multiple_secrets_multiple_findings():
    text = "a = AKIAIOSFODNN7EXAMPLE\nb = ghp_" + "q" * 36 + "\n"
    red, findings = redact(text)
    kinds = {f.kind for f in findings}
    assert "aws_access_key_id" in kinds
    assert "github_token" in kinds
    assert len(findings) >= 2


def test_finding_line_numbers():
    text = "line1\nkey = AKIAIOSFODNN7EXAMPLE\nline3\n"
    _, findings = redact(text)
    assert findings[0].line == 2


def test_findings_sorted_by_line():
    text = "b = ghp_" + "q" * 36 + "\na = AKIAIOSFODNN7EXAMPLE\n"
    _, findings = redact(text)
    lines = [f.line for f in findings]
    assert lines == sorted(lines)


def test_finding_is_dataclass():
    _, findings = redact("k = AKIAIOSFODNN7EXAMPLE")
    assert isinstance(findings[0], RedactionFinding)


def test_redaction_deterministic():
    text = "k = AKIAIOSFODNN7EXAMPLE and t = ghp_" + "m" * 36
    assert redact(text)[0] == redact(text)[0]


def test_does_not_leak_secret_in_finding():
    _, findings = redact("k = AKIAIOSFODNN7EXAMPLE")
    for f in findings:
        assert "AKIA" not in f.kind
