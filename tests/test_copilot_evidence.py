import pytest
from pydantic import ValidationError

from byzantine_resolve.copilot import (
    AdvisoryRequest,
    DemoProvider,
    ObservationContext,
)


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("unverified", "Evidence review: 1 unverified"),
        ("confirmed", "Evidence analysis: 1 confirmed"),
        ("contradicted", "Evidence caution: 1 contradicted"),
    ],
)
def test_evidence_status_guidance(status, expected):
    request = AdvisoryRequest(
        question="Review investigation evidence",
        evidence_context=(
            ObservationContext(
                title="Network configuration",
                status=status,
            ),
        ),
    )

    result = DemoProvider().advise(request)

    assert expected in result.guidance
    assert result.advisory_only is True


def test_mixed_evidence_statuses():
    request = AdvisoryRequest(
        question="Review collected observations",
        evidence_context=(
            ObservationContext(title="First", status="unverified"),
            ObservationContext(title="Second", status="confirmed"),
            ObservationContext(title="Third", status="contradicted"),
        ),
    )

    result = DemoProvider().advise(request)

    assert "Evidence review: 1 unverified" in result.guidance
    assert "Evidence analysis: 1 confirmed" in result.guidance
    assert "Evidence caution: 1 contradicted" in result.guidance


def test_invalid_evidence_status():
    with pytest.raises(ValidationError):
        ObservationContext(
            title="Invalid observation",
            status="automatically_verified",
        )


def test_empty_evidence_context():
    result = DemoProvider().advise(AdvisoryRequest(question="Begin investigation"))

    assert "Evidence review:" not in result.guidance
    assert "Evidence analysis:" not in result.guidance
    assert "Evidence caution:" not in result.guidance
    assert result.advisory_only is True
