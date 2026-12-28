"""
AI Safety Assistant & Controlled Automation API Routes — Modules 8 & 9
"""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_active_user
from app.models.user import User
from app.schemas.assistant import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantConversationSummary,
    AutomationExecutionResponse,
    AutomationRuleCreate,
    AutomationRuleResponse,
    AutomationRuleUpdate,
)
from app.services.assistant_service import AssistantService, assistant_service
from app.services.automation_service import AutomationService

assistant_router = APIRouter(prefix="/assistant", tags=["AI Safety Assistant"])
automations_router = APIRouter(prefix="/automations", tags=["Safety Automations"])


@assistant_router.post("/chat", response_model=AssistantChatResponse)
async def chat_with_assistant(
    req: AssistantChatRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> AssistantChatResponse:
    """
    Multilingual (EN/HI/PA) women's safety assistant.
    Crisis fast-path executes BEFORE any LLM call. Never delays SOS.
    """
    return await assistant_service.chat(db, current_user, req)


@assistant_router.get("/conversations", response_model=list[AssistantConversationSummary])
async def list_conversations(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[AssistantConversationSummary]:
    rows = await AssistantService.list_conversations(db, current_user.id)
    return [AssistantConversationSummary.model_validate(r) for r in rows]


@assistant_router.delete("/conversations/{conversation_id}", status_code=status.HTTP_200_OK)
async def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await AssistantService.delete_conversation(db, current_user.id, conversation_id)
    return {"status": "deleted", "message": "Conversation history deleted."}


# ─── Controlled Safety Automations ────────────────────────────────────────────

@automations_router.get("", response_model=list[AutomationRuleResponse])
async def list_automation_rules(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[AutomationRuleResponse]:
    rules = await AutomationService.list_rules(db, current_user.id)
    return [AutomationRuleResponse.model_validate(r) for r in rules]


@automations_router.post("", response_model=AutomationRuleResponse, status_code=status.HTTP_201_CREATED)
async def create_automation_rule(
    req: AutomationRuleCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> AutomationRuleResponse:
    rule = await AutomationService.create_rule(db, current_user, req)
    return AutomationRuleResponse.model_validate(rule)


@automations_router.patch("/{rule_id}", response_model=AutomationRuleResponse)
async def update_automation_rule(
    rule_id: uuid.UUID,
    req: AutomationRuleUpdate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> AutomationRuleResponse:
    rule = await AutomationService.update_rule(db, current_user.id, rule_id, req)
    return AutomationRuleResponse.model_validate(rule)


@automations_router.delete("/{rule_id}", status_code=status.HTTP_200_OK)
async def delete_automation_rule(
    rule_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await AutomationService.delete_rule(db, current_user.id, rule_id)
    return {"status": "deleted", "message": "Automation rule deleted."}


@automations_router.post("/{rule_id}/test-trigger", response_model=AutomationExecutionResponse)
async def test_trigger_automation(
    rule_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> AutomationExecutionResponse:
    execution = await AutomationService.execute_rule(db, current_user.id, rule_id)
    return AutomationExecutionResponse.model_validate(execution)


@automations_router.get("/{rule_id}/executions", response_model=list[AutomationExecutionResponse])
async def list_automation_executions(
    rule_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[AutomationExecutionResponse]:
    rows = await AutomationService.list_executions(db, current_user.id, rule_id)
    return [AutomationExecutionResponse.model_validate(r) for r in rows]
