from fastapi import APIRouter

from api._meetings import (
    MeetingCreate,
    MeetingResponse,
    create_meeting_record,
    list_meeting_records,
    meeting_to_response,
)

router = APIRouter()


@router.post("", response_model=MeetingResponse, status_code=201)
async def create_meeting(payload: MeetingCreate) -> MeetingResponse:
    meeting = await create_meeting_record(payload.title)
    return await meeting_to_response(meeting)


@router.get("", response_model=list[MeetingResponse])
async def list_meetings() -> list[MeetingResponse]:
    meetings = await list_meeting_records()
    return [await meeting_to_response(meeting) for meeting in meetings]
