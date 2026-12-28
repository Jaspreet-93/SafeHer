"""Unit tests for Phase 6 community service: coordinate fuzzing and state machine."""

import pytest

from app.core.errors import ValidationException
from app.services.community_service import (
    FUZZ_MAX_METRES,
    FUZZ_MIN_METRES,
    compute_display_coordinates,
    validate_transition,
)
from app.services.place_service import haversine_distance


class TestCoordinateFuzzing:
    def test_harassment_coordinates_displaced_within_bounds(self):
        lat, lng = 28.6139, 77.2090
        disp_lat, disp_lng, is_fuzzed = compute_display_coordinates(
            lat, lng, "harassment", seed="report-seed-1"
        )
        assert is_fuzzed is True
        dist_m = haversine_distance(lat, lng, disp_lat, disp_lng) * 1000.0
        assert FUZZ_MIN_METRES - 2.0 <= dist_m <= FUZZ_MAX_METRES + 2.0

    def test_harassment_fuzzing_is_deterministic_anti_triangulation(self):
        lat, lng = 28.6139, 77.2090
        first = compute_display_coordinates(lat, lng, "harassment", seed="same-seed")
        second = compute_display_coordinates(lat, lng, "harassment", seed="same-seed")
        assert first == second

    def test_different_seeds_produce_different_offsets(self):
        lat, lng = 28.6139, 77.2090
        a = compute_display_coordinates(lat, lng, "harassment", seed="seed-a")
        b = compute_display_coordinates(lat, lng, "harassment", seed="seed-b")
        assert (a[0], a[1]) != (b[0], b[1])

    def test_non_sensitive_category_not_fuzzed(self):
        lat, lng = 28.6139, 77.2090
        disp_lat, disp_lng, is_fuzzed = compute_display_coordinates(
            lat, lng, "street_lighting", seed="report-seed-2"
        )
        assert is_fuzzed is False
        assert disp_lat == lat
        assert disp_lng == lng


class TestModerationStateMachine:
    @pytest.mark.parametrize(
        "src,dst",
        [
            ("submitted", "under_review"),
            ("submitted", "verified"),
            ("submitted", "rejected"),
            ("under_review", "verified"),
            ("under_review", "rejected"),
            ("verified", "resolved"),
            ("verified", "rejected"),
            ("rejected", "under_review"),
        ],
    )
    def test_valid_transitions_allowed(self, src: str, dst: str):
        validate_transition(src, dst)

    @pytest.mark.parametrize(
        "src,dst",
        [
            ("submitted", "resolved"),
            ("under_review", "resolved"),
            ("rejected", "verified"),
            ("resolved", "verified"),
            ("resolved", "rejected"),
            ("resolved", "under_review"),
        ],
    )
    def test_illegal_transitions_rejected(self, src: str, dst: str):
        with pytest.raises(ValidationException):
            validate_transition(src, dst)
