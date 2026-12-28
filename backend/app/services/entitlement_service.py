"""
Feature Entitlement Service — Module 17

NON-NEGOTIABLE SAFETY RULE (Requirement #14):
  SOS, 112 calling, emergency contacts, basic location sharing, and essential
  emergency notifications MUST NEVER be gated behind any paid plan or active
  subscription status.
"""

NEVER_GATED_FEATURES: frozenset[str] = frozenset(
    {
        "sos",
        "call_112",
        "emergency_contacts",
        "basic_location_sharing",
        "emergency_notifications",
    }
)

_PLAN_FEATURES: dict[str, frozenset[str]] = {
    "free": frozenset(),
    "premium": frozenset({"extended_history", "advanced_analytics", "priority_support"}),
    "organization": frozenset(
        {"extended_history", "advanced_analytics", "priority_support", "org_dashboard"}
    ),
}

ALL_FEATURES: tuple[str, ...] = tuple(
    sorted(NEVER_GATED_FEATURES | _PLAN_FEATURES["organization"])
)


class EntitlementService:
    @staticmethod
    def check(feature: str, plan_code: str, subscription_status: str = "active") -> bool:
        """Returns True if feature is allowed. Emergency features ALWAYS return True."""
        if feature in NEVER_GATED_FEATURES:
            return True
        if subscription_status != "active":
            return False
        return feature in _PLAN_FEATURES.get(plan_code, frozenset())

    @staticmethod
    def effective_map(plan_code: str, subscription_status: str = "active") -> dict[str, bool]:
        return {
            f: EntitlementService.check(f, plan_code, subscription_status)
            for f in ALL_FEATURES
        }
