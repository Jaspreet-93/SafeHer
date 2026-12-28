"""
Controlled AI Safety Automation Engine — Module 9

Safety Guarantees:
  • Sensitive actions (`notify_contacts`, `send_email`, `send_push`) REQUIRE
    explicit `consent_granted = True` before enabling or executing.
  • Every execution writes an append-only `AutomationExecution` audit entry.
  • Completely isolated from the SOS critical path — never delays SOS.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundException, ValidationException
from app.models.assistant import AutomationExecution, AutomationRule
from app.models.user import User
from app.schemas.assistant import AutomationRuleCreate, AutomationRuleUpdate

SENSITIVE_ACTIONS = frozenset({"notify_contacts", "send_email", "send_push"})


class AutomationService:
    @staticmethod
    async def create_rule(
        db: AsyncSession, user: User, req: AutomationRuleCreate
    ) -> AutomationRule:
        if req.is_enabled and req.action_type in SENSITIVE_ACTIONS and not req.consent_granted:
            raise ValidationException(
                "Explicit user consent is required to enable sensitive automation actions."
            )

        now = datetime.now(timezone.utc)
        rule = AutomationRule(
            user_id=user.id,
            name=req.name.strip(),
            trigger_event=req.trigger_event,
            action_type=req.action_type,
            condition_note=req.condition_note.strip() if req.condition_note else None,
            consent_granted=req.consent_granted,
            consent_granted_at=now if req.consent_granted else None,
            is_enabled=req.is_enabled,
            max_retries=req.max_retries,
            created_at=now,
            updated_at=now,
        )
        db.add(rule)
        await db.commit()
        await db.refresh(rule)
        return rule

    @staticmethod
    async def list_rules(db: AsyncSession, user_id: uuid.UUID) -> list[AutomationRule]:
        res = await db.execute(
            select(AutomationRule)
            .where(AutomationRule.user_id == user_id)
            .order_by(AutomationRule.created_at.desc())
        )
        return list(res.scalars().all())

    @staticmethod
    async def get_rule(
        db: AsyncSession, user_id: uuid.UUID, rule_id: uuid.UUID
    ) -> AutomationRule:
        res = await db.execute(
            select(AutomationRule).where(
                AutomationRule.id == rule_id, AutomationRule.user_id == user_id
            )
        )
        rule = res.scalar_one_or_none()
        if not rule:
            raise NotFoundException("Automation rule not found")
        return rule

    @staticmethod
    async def update_rule(
        db: AsyncSession,
        user_id: uuid.UUID,
        rule_id: uuid.UUID,
        req: AutomationRuleUpdate,
    ) -> AutomationRule:
        rule = await AutomationService.get_rule(db, user_id, rule_id)
        now = datetime.now(timezone.utc)

        if req.consent_granted is not None:
            rule.consent_granted = req.consent_granted
            rule.consent_granted_at = now if req.consent_granted else None
            if not req.consent_granted and rule.action_type in SENSITIVE_ACTIONS:
                rule.is_enabled = False

        next_enabled = req.is_enabled if req.is_enabled is not None else rule.is_enabled
        if next_enabled and rule.action_type in SENSITIVE_ACTIONS and not rule.consent_granted:
            raise ValidationException(
                "Explicit user consent is required to enable sensitive automation actions."
            )

        if req.name is not None:
            rule.name = req.name.strip()
        if req.condition_note is not None:
            rule.condition_note = req.condition_note.strip()
        if req.is_enabled is not None:
            rule.is_enabled = req.is_enabled

        rule.updated_at = now
        await db.commit()
        await db.refresh(rule)
        return rule

    @staticmethod
    async def delete_rule(
        db: AsyncSession, user_id: uuid.UUID, rule_id: uuid.UUID
    ) -> None:
        rule = await AutomationService.get_rule(db, user_id, rule_id)
        await db.delete(rule)
        await db.commit()

    @staticmethod
    async def execute_rule(
        db: AsyncSession, user_id: uuid.UUID, rule_id: uuid.UUID
    ) -> AutomationExecution:
        """
        Executes a rule safely with consent & enabled guards and records an
        append-only audit entry. External actions run honestly as [MOCK] dry-runs.
        """
        rule = await AutomationService.get_rule(db, user_id, rule_id)
        now = datetime.now(timezone.utc)

        if not rule.is_enabled:
            status_val = "skipped_disabled"
            details = "Rule is disabled; no action executed."
        elif rule.action_type in SENSITIVE_ACTIONS and not rule.consent_granted:
            status_val = "skipped_no_consent"
            details = "Consent not granted for sensitive action; execution blocked."
        else:
            status_val = "succeeded"
            if rule.action_type == "record_event":
                details = f"Recorded safety automation event for trigger '{rule.trigger_event}'."
            else:
                details = (
                    f"[MOCK] Executed '{rule.action_type}' for trigger '{rule.trigger_event}'. "
                    "External provider dispatch is mocked in development."
                )

        execution = AutomationExecution(
            rule_id=rule.id,
            user_id=user_id,
            trigger_event=rule.trigger_event,
            action_type=rule.action_type,
            status=status_val,
            attempts=1,
            details=details,
            executed_at=now,
        )
        db.add(execution)
        await db.commit()
        await db.refresh(execution)
        return execution

    @staticmethod
    async def list_executions(
        db: AsyncSession, user_id: uuid.UUID, rule_id: uuid.UUID
    ) -> list[AutomationExecution]:
        # Ownership check
        await AutomationService.get_rule(db, user_id, rule_id)
        res = await db.execute(
            select(AutomationExecution)
            .where(
                AutomationExecution.rule_id == rule_id,
                AutomationExecution.user_id == user_id,
            )
            .order_by(AutomationExecution.executed_at.desc())
            .limit(50)
        )
        return list(res.scalars().all())
