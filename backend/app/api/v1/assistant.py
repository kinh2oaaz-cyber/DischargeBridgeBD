"""DxGPT-powered patient assistant.

Safety order for every message:
1. deterministic warning engine (never waits for AI),
2. emergency -> fixed escalation answer, the AI is not called,
3. otherwise DxGPT answers from minimised confirmed context,
4. the answer is screened for unsafe treatment advice before display.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import not_found
from app.core.security import enforce_rate_limit, get_current_user
from app.models import AssistantConversation, AssistantMessage, User, utcnow
from app.schemas.assistant import (
    AssistantReplyOut,
    AssistantWarningOut,
    ConversationCreate,
    ConversationDetailOut,
    ConversationOut,
    MessageIn,
    MessageOut,
)
from app.services import assistant as assistant_service
from app.services import dxgpt
from app.services.authz import require_patient_access
from app.services.recovery import record_warning_from_text
from app.services.warning_engine import DISCLAIMER, evaluate_text

router = APIRouter(prefix="/assistant", tags=["assistant"])

ASSISTANT_NOTICE = (
    "DischargeBridge BD's AI assistant provides informational support based on available "
    "medical records and approved content. It does not replace professional medical advice, "
    "diagnosis or treatment."
)


def _conversation(db: Session, user: User, conversation_id: uuid.UUID) -> AssistantConversation:
    conversation = db.get(AssistantConversation, conversation_id)
    if conversation is None or conversation.deleted_at is not None or conversation.user_id != user.id:
        raise not_found("Conversation not found")
    return conversation


def _message_out(message: AssistantMessage) -> MessageOut:
    return MessageOut.model_validate(message)


@router.post("/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationOut:
    conversation = AssistantConversation(
        user_id=user.id, title=payload.title, locale=payload.locale
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return ConversationOut.model_validate(conversation)


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ConversationOut]:
    rows = (
        db.execute(
            select(AssistantConversation)
            .where(
                AssistantConversation.user_id == user.id,
                AssistantConversation.deleted_at.is_(None),
            )
            .order_by(AssistantConversation.updated_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )
    return [ConversationOut.model_validate(row) for row in rows]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(
    conversation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetailOut:
    conversation = _conversation(db, user, conversation_id)
    messages = (
        db.execute(
            select(AssistantMessage)
            .where(AssistantMessage.conversation_id == conversation.id)
            .order_by(AssistantMessage.created_at.asc())
        )
        .scalars()
        .all()
    )
    return ConversationDetailOut(
        conversation=ConversationOut.model_validate(conversation),
        messages=[_message_out(row) for row in messages],
    )


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    conversation = _conversation(db, user, conversation_id)
    conversation.deleted_at = utcnow()
    db.commit()
    return {"detail": "Conversation deleted"}


@router.post(
    "/conversations/{conversation_id}/messages", response_model=AssistantReplyOut
)
async def send_message(
    conversation_id: uuid.UUID,
    payload: MessageIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AssistantReplyOut:
    conversation = _conversation(db, user, conversation_id)
    enforce_rate_limit(f"assistant:{user.id}", settings.AI_RATE_LIMIT_PER_MINUTE)

    locale = payload.locale or (conversation.locale if conversation.locale in ("en", "bn") else "en")
    content = payload.content.strip()

    # Which patient's context (if any) may be used?
    context_patient_id: uuid.UUID | None = None
    if payload.patient_id is not None:
        require_patient_access(db, user, payload.patient_id, scope="discharges")
        context_patient_id = payload.patient_id
    elif user.role == "patient":
        context_patient_id = user.id

    user_message = AssistantMessage(
        conversation_id=conversation.id, role="user", content=content, status="ok"
    )
    db.add(user_message)
    db.flush()

    # 1-2. Deterministic check first - the emergency path never waits for the AI.
    matches, unreviewed = evaluate_text(db, content)
    emergency = any(rule.level == "emergency" for rule in matches)
    warning = AssistantWarningOut(
        matches=[
            {
                "code": rule.code,
                "level": rule.level,
                "title_en": rule.title_en,
                "title_bn": rule.title_bn,
                "action_en": rule.action_en,
                "action_bn": rule.action_bn,
                "reviewed": rule.review_status == "approved",
            }
            for rule in matches
        ],
        emergency=emergency,
        unreviewed=unreviewed,
        disclaimer=DISCLAIMER,
    )

    if emergency:
        if context_patient_id is not None:
            record_warning_from_text(
                db,
                patient_user_id=context_patient_id,
                discharge_record_id=None,
                text=content,
                actor=user,
                request=request,
            )
        actions = " ".join(
            (rule.action_bn if locale == "bn" and rule.action_bn else rule.action_en)
            for rule in matches[:2]
        )
        assistant_message = AssistantMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=f"{assistant_service.EMERGENCY_MESSAGE[locale]} {actions}".strip(),
            provider="deterministic-warning-engine",
            sources=[],
            safety_flags=["emergency"],
            status="emergency",
        )
        db.add(assistant_message)
        conversation.updated_at = utcnow()
        db.commit()
        db.refresh(user_message)
        db.refresh(assistant_message)
        return AssistantReplyOut(
            user_message=_message_out(user_message),
            assistant_message=_message_out(assistant_message),
            warning=warning,
            provider_available=True,
        )

    # 3. Ask DxGPT with minimised context.
    provider_available = dxgpt.is_configured()
    if not provider_available:
        assistant_message = AssistantMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=assistant_service.UNAVAILABLE_MESSAGE[locale],
            provider=None,
            sources=[],
            safety_flags=["provider_not_configured"],
            status="fallback",
        )
        db.add(assistant_message)
        conversation.updated_at = utcnow()
        db.commit()
        db.refresh(user_message)
        db.refresh(assistant_message)
        return AssistantReplyOut(
            user_message=_message_out(user_message),
            assistant_message=_message_out(assistant_message),
            warning=warning,
            provider_available=False,
        )

    context = (
        assistant_service.build_patient_context(db, context_patient_id)
        if context_patient_id is not None
        else ""
    )
    history_rows = (
        db.execute(
            select(AssistantMessage)
            .where(
                AssistantMessage.conversation_id == conversation.id,
                AssistantMessage.id != user_message.id,
            )
            .order_by(AssistantMessage.created_at.desc())
            .limit(4)
        )
        .scalars()
        .all()
    )
    history = [(row.role, row.content) for row in reversed(history_rows)]
    question = assistant_service.build_question(context, content, history)

    try:
        result = await dxgpt.run_ask(question, lang=locale)
        answer = result.get("answer") or ""
        sources = result.get("sources") or []
        provider = result.get("provider")
    except dxgpt.DxGPTUnavailable:
        answer, sources, provider = "", [], None
        provider_available = False
    except dxgpt.DxGPTError:
        answer, sources, provider = "", [], None
        provider_available = False

    flags = assistant_service.screen_answer(answer) if answer else ["provider_error"]
    if not answer:
        final_text = assistant_service.UNAVAILABLE_MESSAGE[locale]
        message_status = "fallback"
    elif flags:
        final_text = assistant_service.SAFE_FALLBACK[locale]
        message_status = "fallback"
    else:
        final_text = answer
        message_status = "ok"

    # Provenance labels: what the answer was grounded on (never a fake citation).
    grounding = [
        {
            "kind": "patient_record" if context else "general_information",
            "title": "Your DischargeBridge records" if context else "General medical information",
        }
    ]
    if message_status == "ok" and (
        flags or assistant_service.mentions_medication(final_text)
    ):
        flags = [*flags, "verify_with_professional"]

    assistant_message = AssistantMessage(
        conversation_id=conversation.id,
        role="assistant",
        content=final_text,
        provider=provider,
        sources=[*grounding, *sources],
        safety_flags=flags,
        status=message_status,
    )
    db.add(assistant_message)
    conversation.updated_at = utcnow()
    if conversation.title is None:
        conversation.title = content[:80]
    db.commit()
    db.refresh(user_message)
    db.refresh(assistant_message)
    return AssistantReplyOut(
        user_message=_message_out(user_message),
        assistant_message=_message_out(assistant_message),
        warning=warning,
        provider_available=provider_available,
    )
