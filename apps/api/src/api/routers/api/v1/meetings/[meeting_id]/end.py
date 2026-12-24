from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path

from api._meetings import (
    MeetingResponse,
    finalize_meeting_record,
    get_meeting_record,
    meeting_to_response,
    parse_coach_summary,
    run_coach_agent,
)
from api.auth import CurrentUser

router = APIRouter()


@router.post("", response_model=MeetingResponse)
async def end_meeting(meeting_id: Annotated[UUID, Path()], user: CurrentUser) -> MeetingResponse:
    meeting = await get_meeting_record(meeting_id, user.id)
    if meeting is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    prompt = (
        "Tu es le rapporteur de la réunion. Produis un compte rendu en français à partir du transcript.\n"
        f"Titre : {meeting.title}\n"
        f"Transcript :\n{meeting.transcript}\n\n"
        "Réponds uniquement avec un objet JSON valide : "
        '{"summary": "compte rendu en Markdown", "action_items": ["action 1", "action 2"]}.'
    )
    raw = await run_coach_agent(prompt)
    summary, action_items = parse_coach_summary(raw)
    finalized = await finalize_meeting_record(meeting_id, user.id, summary=summary, action_items=action_items)
    if finalized is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return await meeting_to_response(finalized, user.id)
