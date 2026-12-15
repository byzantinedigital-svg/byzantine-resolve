"""Tests for local privacy and sensitive information redaction."""

from dataclasses import FrozenInstanceError

import pytest

from byzantine_resolve.privacy import (
    MAX_INPUT_LENGTH,
    RedactionFinding,
    SanitizationResult,
    sanitize_text,
)


@pytest.mark.parametrize(
    "value, category, replacement",
    [
        ("password=example123", "credential", "[REDACTED_CREDENTIAL]"),
        ("passwd: example123", "credential", "[REDACTED_CREDENTIAL]"),
        ("pwd=example123", "credential", "[REDACTED_CREDENTIAL]"),
        ("api_key=example123", "credential", "[REDACTED_CREDENTIAL]"),
        ("access_token=example123", "credential", "[REDACTED_CREDENTIAL]"),
        ("refresh_token=example123", "credential", "[REDACTED_CREDENTIAL]"),
        ("client_secret=example123", "credential", "[REDACTED_CREDENTIAL]"),
        ("secret=example123", "credential", "[REDACTED_CREDENTIAL]"),
        ("Bearer abc.def.ghi", "bearer_token", "[REDACTED_TOKEN]"),
        ("user@example.com", "email", "[REDACTED_EMAIL]"),
        ("192.168.1.100", "ipv4", "[REDACTED_IP]"),
        ("AA:BB:CC:DD:EE:FF", "mac_address", "[REDACTED_MAC]"),
        ("AA-BB-CC-DD-EE-FF", "mac_address", "[REDACTED_MAC]"),
        (r"C:\Users\ExampleUser", "windows_user_path", "[REDACTED_USER_PATH]"),
        ("/home/exampleuser", "linux_user_path", "[REDACTED_USER_PATH]"),
        ("/Users/exampleuser", "linux_user_path", "[REDACTED_USER_PATH]"),
    ],
)
def test_sensitive_pattern_redaction(value, category, replacement):
    result = sanitize_text(value)

    assert value not in result.text
    assert result.text == replacement
    assert result.replacements == 1
    assert result.contains_sensitive_data is True
    assert result.findings == (
        RedactionFinding(category=category, count=1),
    )


@pytest.mark.parametrize(
    "key_type",
    ["PRIVATE KEY", "RSA PRIVATE KEY", "OPENSSH PRIVATE KEY"],
)
def test_private_key_redaction(key_type):
    value = (
        f"-----BEGIN {key_type}-----\n"
        "example-private-key-content\n"
        f"-----END {key_type}-----"
    )

    result = sanitize_text(value)

    assert result.text == "[REDACTED_PRIVATE_KEY]"
    assert result.replacements == 1
    assert "example-private-key-content" not in result.text


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Check DNS resolution.",
        "The workstation cannot connect to the network.",
        "Review confirmed evidence before reaching a conclusion.",
        "The account is locked.",
        "Run nslookup example.com.",
    ],
)
def test_preserves_nonsensitive_text(text):
    result = sanitize_text(text)

    assert result.text == text
    assert result.replacements == 0
    assert result.findings == ()
    assert result.contains_sensitive_data is False


def test_multiple_sensitive_categories():
    text = (
        "Contact user@example.com\n"
        "Host: 192.168.1.100\n"
        "password=example123"
    )

    result = sanitize_text(text)

    assert result.replacements == 3
    assert len(result.findings) == 3
    assert "user@example.com" not in result.text
    assert "192.168.1.100" not in result.text
    assert "example123" not in result.text


def test_repeated_sensitive_category():
    result = sanitize_text(
        "first@example.com and second@example.com"
    )

    assert result.replacements == 2
    assert result.findings == (
        RedactionFinding(category="email", count=2),
    )


def test_preserves_surrounding_context():
    result = sanitize_text(
        "DNS request to 192.168.1.100 failed."
    )

    assert result.text == "DNS request to [REDACTED_IP] failed."


def test_redaction_is_idempotent():
    first = sanitize_text("Contact user@example.com")
    second = sanitize_text(first.text)

    assert second.text == first.text
    assert second.replacements == 0


def test_case_insensitive_credentials():
    result = sanitize_text("PASSWORD=example123")

    assert result.text == "[REDACTED_CREDENTIAL]"


def test_maximum_input_length():
    text = "x" * MAX_INPUT_LENGTH

    assert sanitize_text(text).text == text


def test_rejects_oversized_input():
    with pytest.raises(ValueError, match="size limit"):
        sanitize_text("x" * (MAX_INPUT_LENGTH + 1))


@pytest.mark.parametrize("value", [None, 123, [], {}, b"example"])
def test_rejects_invalid_input_types(value):
    with pytest.raises(TypeError, match="must be a string"):
        sanitize_text(value)


def test_sanitization_result_is_immutable():
    result = SanitizationResult(text="Example", findings=())

    with pytest.raises(FrozenInstanceError):
        result.text = "Modified"


def test_redaction_finding_is_immutable():
    finding = RedactionFinding(category="email", count=1)

    with pytest.raises(FrozenInstanceError):
        finding.count = 2


def test_metadata_does_not_retain_original_secret():
    secret = "example-sensitive-password"
    result = sanitize_text(f"password={secret}")

    assert secret not in repr(result.findings)
    assert secret not in repr(result)
