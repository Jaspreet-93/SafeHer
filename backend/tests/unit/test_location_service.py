"""Unit tests for location service math: safety score and nearest safe place logic."""
import pytest

from app.services.location_service import (
    SAFE_THRESHOLD_KM,
    _distance_to_safety_score,
)


class TestSafetyScoreFormula:
    def test_zero_distance_gives_perfect_score(self):
        assert _distance_to_safety_score(0.0) == 100.0

    def test_max_distance_gives_zero_score(self):
        assert _distance_to_safety_score(10.0) == 0.0

    def test_beyond_max_distance_clamps_to_zero(self):
        assert _distance_to_safety_score(50.0) == 0.0

    def test_midpoint_gives_fifty(self):
        assert _distance_to_safety_score(5.0) == pytest.approx(50.0, abs=0.1)

    def test_safe_threshold_gives_high_score(self):
        # 500m (0.5 km) should give a score > 90
        score = _distance_to_safety_score(SAFE_THRESHOLD_KM)
        assert score > 90.0, f"500m from safe place should score > 90, got {score}"

    def test_score_monotonically_decreases(self):
        distances = [0.0, 1.0, 2.5, 5.0, 7.5, 10.0]
        scores = [_distance_to_safety_score(d) for d in distances]
        for i in range(len(scores) - 1):
            assert scores[i] >= scores[i + 1], (
                f"Score should decrease with distance: {scores[i]:.1f} < {scores[i+1]:.1f}"
            )

    def test_score_always_in_valid_range(self):
        for dist in [0.0, 0.5, 1.0, 3.0, 5.0, 8.0, 10.0, 20.0, 100.0]:
            score = _distance_to_safety_score(dist)
            assert 0.0 <= score <= 100.0, f"Score {score} out of range for dist={dist}"
