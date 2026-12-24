from fastapi import APIRouter

from api._meetings import (
    MeetingCreate,
    MeetingResponse,
    create_meeting_record,
    list_meeting_records,
    meeting_to_response,
)
from api.auth import CurrentUser

router = APIRouter()


@router.post("", response_model=MeetingResponse, status_code=201)
async def create_meeting(payload: MeetingCreate, user: CurrentUser) -> MeetingResponse:
    meeting = await create_meeting_record(
        payload.title,
        user.id,
        coaching_profile=payload.coaching_profile,
        consent_given=payload.consent_given,
    )
    return await meeting_to_response(meeting, user.id)


@router.get("", response_model=list[MeetingResponse])
async def list_meetings(user: CurrentUser) -> list[MeetingResponse]:
    meetings = await list_meeting_records(user.id)
    return [await meeting_to_response(meeting, user.id) for meeting in meetings]
