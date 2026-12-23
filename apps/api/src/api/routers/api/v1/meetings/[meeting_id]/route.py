from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path

from api._meetings import MeetingResponse, get_meeting_record, meeting_to_response

router = APIRouter()


@router.get("", response_model=MeetingResponse)
async def get_meeting(meeting_id: Annotated[UUID, Path()]) -> MeetingResponse:
    meeting = await get_meeting_record(meeting_id)
    if meeting is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return await meeting_to_response(meeting)
