import pytest
from pydantic import ValidationError

from byzantine_resolve.copilot import (
    AdvisoryRequest,
    AdvisoryResponse,
    DemoProvider,
    DiagnosticOption,
    preview_redaction,
)


def test_demo_advisory():
    result = DemoProvider().advise(AdvisoryRequest(question="Check DNS"))
    assert result.provider == "demo"
    assert result.advisory_only
    assert "verified evidence" in result.guidance


@pytest.mark.parametrize("question", ["", "  ", "x" * 4001])
def test_invalid_question(question):
    with pytest.raises(ValidationError):
        AdvisoryRequest(question=question)


@pytest.mark.parametrize(
    "value", ["password=abc", "Bearer abc.def", "a@example.com", "192.168.1.1"]
)
def test_redaction(value):
    result = preview_redaction(value)
    assert value not in result.text
    assert result.replacements == 1


def test_clean_preview():
    assert preview_redaction("Check DNS").replacements == 0


def test_size_limit():
    with pytest.raises(ValueError):
        preview_redaction("x" * 100001)


def test_advisory_response_rejects_non_advisory_mode():
    with pytest.raises(ValidationError):
        AdvisoryResponse(
            provider="demo",
            guidance="Test guidance",
            advisory_only=False,
        )


def test_demo_recommends_available_diagnostic():
    request = AdvisoryRequest(
        question="Why is DNS failing?",
        available_actions=(
            DiagnosticOption(
                action_id="check_dns",
                title="Test DNS resolution",
                command="nslookup example.com",
            ),
        ),
    )

    result = DemoProvider().advise(request)

    assert "Test DNS resolution" in result.guidance
    assert "nslookup example.com" in result.guidance
    assert result.advisory_only is True


def test_demo_handles_no_available_diagnostics():
    request = AdvisoryRequest(
        question="What should I do next?",
        available_actions=(),
    )

    result = DemoProvider().advise(request)

    assert "No additional diagnostic actions" in result.guidance
    assert result.advisory_only is True
