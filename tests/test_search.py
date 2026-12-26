"""Tests for RRF. These need no database. Fill the expected values by hand first."""

import pytest

from paperpilot.search import rrf


def test_rrf_single_ranking_keeps_order():
    scores = rrf([[10, 20, 30]], k=60)
    assert sorted(scores, key=scores.get, reverse=True) == [10, 20, 30]


def test_rrf_rewards_agreement():
    # chunk 3 is 3rd in vector search but 1st in keyword search
    scores = rrf([[1, 2, 3], [3, 1]], k=60)
    assert scores[1] == pytest.approx(1/61 + 1/62)  
    assert scores[3] == pytest.approx(1/63 + 1/61)
    assert scores[2] == pytest.approx(1/62)
    assert sorted(scores, key=scores.get, reverse=True) == [1, 3, 2]


def test_rrf_empty():
    assert rrf([]) == {}
