from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path

from api._meetings import (
    ChatRequest,
    ChatResponse,
    add_chat_record,
    get_meeting_record,
    run_coach_agent,
)
from api.auth import CurrentUser

router = APIRouter()


@router.post("", response_model=ChatResponse)
async def chat(meeting_id: Annotated[UUID, Path()], payload: ChatRequest, user: CurrentUser) -> ChatResponse:
    meeting = await get_meeting_record(meeting_id, user.id)
    if meeting is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    saved = await add_chat_record(meeting_id, user.id, "user", payload.message)
    if saved is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    prompt = (
        "Tu es le coach de la réunion. Réponds en français, de façon concise et actionnable.\n"
        f"Titre de la réunion : {meeting.title}\n"
        f"Transcript :\n{meeting.transcript or '(pas encore de transcript)'}\n\n"
        f"Question : {payload.message}\n"
        "Si tu utilises des informations web, cite les URL avec des liens Markdown. "
        "Si l'information est introuvable, dis-le clairement."
    )
    content = await run_coach_agent(prompt)
    saved = await add_chat_record(meeting_id, user.id, "assistant", content)
    if saved is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return ChatResponse(content=content)
