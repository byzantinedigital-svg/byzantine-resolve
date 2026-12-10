import pytest
from pydantic import ValidationError

from byzantine_resolve.prioritization import (
    DiagnosticCandidate,
    rank_diagnostics,
    recommend_diagnostic,
)


def candidate(action_id="check_dns", **scores):
    return DiagnosticCandidate(
        action_id=action_id,
        title="Test diagnostic",
        command="nslookup example.com",
        **scores,
    )


def test_maximum_score():
    action = candidate(
        relevance=40,
        information_value=30,
        evidence_gap=20,
        efficiency=10,
    )
    assert action.score == 100


def test_default_score():
    assert candidate().score == 0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("relevance", 41),
        ("information_value", 31),
        ("evidence_gap", 21),
        ("efficiency", 11),
        ("relevance", -1),
        ("relevance", True),
        ("relevance", 2.5),
    ],
)
def test_invalid_scores(field, value):
    with pytest.raises(ValidationError):
        candidate(**{field: value})


def test_rank_highest_score_first():
    low = candidate("gateway", relevance=10)
    high = candidate("dns", relevance=40)

    assert rank_diagnostics((low, high)) == (high, low)


def test_equal_scores_preserve_order():
    first = candidate("gateway", relevance=20)
    second = candidate("dns", relevance=20)

    assert rank_diagnostics((first, second)) == (first, second)


def test_recommend_highest_score():
    low = candidate("gateway", relevance=10)
    high = candidate("dns", relevance=40)

    assert recommend_diagnostic((low, high)) == high


def test_empty_candidates():
    assert rank_diagnostics(()) == ()
    assert recommend_diagnostic(()) is None


def test_duplicate_candidates_rejected():
    with pytest.raises(ValueError):
        rank_diagnostics((candidate(), candidate()))


def test_explainable_score():
    action = candidate(relevance=30, efficiency=8)

    assert "Relevance: 30/40" in action.explanation
    assert "Efficiency: 8/10" in action.explanation


def test_ranking_does_not_modify_input():
    low = candidate("gateway", relevance=10)
    high = candidate("dns", relevance=40)
    original = (low, high)

    rank_diagnostics(original)

    assert original == (low, high)
