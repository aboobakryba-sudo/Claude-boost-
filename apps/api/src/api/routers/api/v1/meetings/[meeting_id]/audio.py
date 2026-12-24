from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Request, Response

from api._meetings import MeetingResponse, get_meeting_record, meeting_to_response, save_meeting_audio
from api.auth import CurrentUser

router = APIRouter()


@router.post("", response_model=MeetingResponse)
async def upload_audio(
    meeting_id: Annotated[UUID, Path()], request: Request, user: CurrentUser
) -> MeetingResponse:
    data = await request.body()
    if not data:
        raise HTTPException(status_code=400, detail="Audio payload is empty")
    content_type = request.headers.get("content-type", "application/octet-stream")
    meeting = await save_meeting_audio(meeting_id, user.id, data, content_type)
    if meeting is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return await meeting_to_response(meeting, user.id)


@router.get("")
async def download_audio(meeting_id: Annotated[UUID, Path()], user: CurrentUser) -> Response:
    meeting = await get_meeting_record(meeting_id, user.id)
    if meeting is None or meeting.audio_data is None:
        raise HTTPException(status_code=404, detail="Audio not found")
    content_type = meeting.audio_content_type or "application/octet-stream"
    extension = "webm" if "webm" in content_type else "bin"
    return Response(
        content=meeting.audio_data,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="meeting-{meeting.id}.{extension}"'},
    )
