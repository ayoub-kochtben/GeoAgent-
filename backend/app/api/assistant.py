from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.agents.graph import run_agent
from app.core.security import CurrentUser, DbSession, audit, get_owned_project
from app.models import AgentConversation, AgentMessage
from app.schemas.api import ChatIn, ConversationOut, MessageOut

router = APIRouter(tags=["assistant"])


@router.post("/projects/{project_id}/assistant/chat")
def chat(project_id: str, body: ChatIn, user: CurrentUser, db: DbSession) -> dict:
    project = get_owned_project(db, user, project_id)
    if body.conversation_id:
        conv = db.get(AgentConversation, body.conversation_id)
        if conv is None or conv.project_id != project.id or conv.user_id != user.id:
            raise HTTPException(404, "Conversation introuvable.")
    else:
        conv = AgentConversation(project_id=project.id, user_id=user.id)
        db.add(conv)
        db.flush()
    db.add(AgentMessage(conversation_id=conv.id, role="user", content=body.message))
    db.commit()
    period = None
    if body.period_start and body.period_end:
        period = {"start": body.period_start.isoformat(), "end": body.period_end.isoformat()}
    response = run_agent(db, project, user, body.message, conv.id, period)
    msg = AgentMessage(conversation_id=conv.id, role="assistant", content=response["text"], tool_metadata=response)
    db.add(msg)
    audit(db, user, "assistant.chat", "conversation", conv.id, request_id=response["request_id"],
          status=response.get("execution_status"))
    db.commit()
    return {"conversation_id": conv.id, "message": MessageOut.model_validate(msg).model_dump(mode="json")}


@router.get("/projects/{project_id}/conversations")
def list_conversations(project_id: str, user: CurrentUser, db: DbSession) -> list[dict]:
    project = get_owned_project(db, user, project_id)
    convs = (db.query(AgentConversation)
             .filter(AgentConversation.project_id == project.id, AgentConversation.user_id == user.id)
             .order_by(AgentConversation.created_at.desc()).limit(50).all())
    return [{"id": c.id, "created_at": c.created_at.isoformat(),
             "title": next((m.content[:80] for m in c.messages if m.role == "user"), "Conversation"),
             "message_count": len(c.messages)} for c in convs]


@router.get("/conversations/{conversation_id}", response_model=ConversationOut)
def get_conversation(conversation_id: str, user: CurrentUser, db: DbSession) -> ConversationOut:
    conv = db.get(AgentConversation, conversation_id)
    if conv is None or conv.user_id != user.id:
        raise HTTPException(404, "Conversation introuvable.")
    return ConversationOut(id=conv.id, project_id=conv.project_id, created_at=conv.created_at,
                           messages=[MessageOut.model_validate(m) for m in conv.messages])
