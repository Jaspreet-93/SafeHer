"""Unit tests for Journey Guardian & Safety Timer state machines."""

import pytest

from app.core.errors import ValidationException
from app.services.guardian_service import (
    validate_journey_transition,
    validate_timer_transition,
)


class TestJourneyStateMachine:
    @pytest.mark.parametrize(
        "src,dst",
        [
            ("active", "awaiting_checkin_response"),
            ("active", "completed"),
            ("active", "cancelled"),
            ("awaiting_checkin_response", "active"),
            ("awaiting_checkin_response", "completed"),
            ("awaiting_checkin_response", "cancelled"),
            ("awaiting_checkin_response", "escalated"),
            ("escalated", "completed"),
        ],
    )
    def test_valid_journey_transitions(self, src: str, dst: str):
        validate_journey_transition(src, dst)

    @pytest.mark.parametrize(
        "src,dst",
        [
            ("active", "escalated"),  # MUST prompt first!
            ("completed", "active"),
            ("cancelled", "active"),
            ("escalated", "cancelled"),
        ],
    )
    def test_illegal_journey_transitions(self, src: str, dst: str):
        with pytest.raises(ValidationException):
            validate_journey_transition(src, dst)


class TestSafetyTimerStateMachine:
    @pytest.mark.parametrize(
        "src,dst",
        [
            ("running", "reminder_sent"),
            ("running", "expired_grace"),
            ("running", "confirmed_safe"),
            ("running", "cancelled"),
            ("reminder_sent", "expired_grace"),
            ("reminder_sent", "confirmed_safe"),
            ("expired_grace", "confirmed_safe"),
            ("expired_grace", "cancelled"),
            ("expired_grace", "escalated"),
            ("escalated", "confirmed_safe"),
        ],
    )
    def test_valid_timer_transitions(self, src: str, dst: str):
        validate_timer_transition(src, dst)

    @pytest.mark.parametrize(
        "src,dst",
        [
            ("running", "escalated"),  # MUST enter expired_grace prompt first!
            ("reminder_sent", "escalated"),
            ("confirmed_safe", "running"),
            ("cancelled", "running"),
        ],
    )
    def test_illegal_timer_transitions(self, src: str, dst: str):
        with pytest.raises(ValidationException):
            validate_timer_transition(src, dst)
