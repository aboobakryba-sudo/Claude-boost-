import json
from datetime import datetime, timezone
from uuid import UUID

from db import get_session_maker
from db.models.chat_message import ChatMessage
from db.models.meeting import Meeting
from db.models.transcript_segment import TranscriptSegment
from pydantic import BaseModel, Field
from sqlmodel import select


class MeetingCreate(BaseModel):
    title: str = Field(default="Réunion", max_length=200)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    content: str


class ChatMessageResponse(BaseModel):
    id: UUID
    role: str
    content: str
    created_at: datetime


class MeetingResponse(BaseModel):
    id: UUID
    title: str
    status: str
    transcript: str
    summary: str | None = None
    action_items: list[str] = Field(default_factory=list)
    audio_available: bool = False
    messages: list[ChatMessageResponse] = Field(default_factory=list)
    created_at: datetime
    ended_at: datetime | None = None


async def create_meeting_record(title: str) -> Meeting:
    async with get_session_maker()() as session:
        meeting = Meeting(title=title)
        session.add(meeting)
        await session.commit()
        await session.refresh(meeting)
        return meeting


async def list_meeting_records() -> list[Meeting]:
    async with get_session_maker()() as session:
        result = await session.execute(select(Meeting).order_by(Meeting.created_at.desc()))
        return list(result.scalars().all())


async def get_meeting_record(meeting_id: UUID) -> Meeting | None:
    async with get_session_maker()() as session:
        return await session.get(Meeting, meeting_id)


async def set_meeting_transcript(meeting_id: UUID, transcript: str) -> Meeting | None:
    async with get_session_maker()() as session:
        meeting = await session.get(Meeting, meeting_id)
        if meeting is None:
            return None
        meeting.transcript = transcript
        session.add(meeting)
        await session.commit()
        await session.refresh(meeting)
        return meeting


async def add_transcript_segment(
    meeting_id: UUID,
    *,
    speaker_id: str | None,
    text: str,
    start_s: float,
    end_s: float,
    position: int,
) -> None:
    async with get_session_maker()() as session:
        session.add(
            TranscriptSegment(
                meeting_id=meeting_id,
                speaker_id=speaker_id,
                text=text,
                start_s=start_s,
                end_s=end_s,
                position=position,
            )
        )
        await session.commit()


async def save_meeting_audio(meeting_id: UUID, data: bytes, content_type: str) -> Meeting | None:
    async with get_session_maker()() as session:
        meeting = await session.get(Meeting, meeting_id)
        if meeting is None:
            return None
        meeting.audio_data = data
        meeting.audio_content_type = content_type
        session.add(meeting)
        await session.commit()
        await session.refresh(meeting)
        return meeting


async def add_chat_record(meeting_id: UUID, role: str, content: str) -> ChatMessage:
    async with get_session_maker()() as session:
        message = ChatMessage(meeting_id=meeting_id, role=role, content=content)
        session.add(message)
        await session.commit()
        await session.refresh(message)
        return message


async def finalize_meeting_record(
    meeting_id: UUID,
    *,
    summary: str,
    action_items: list[str],
) -> Meeting | None:
    async with get_session_maker()() as session:
        meeting = await session.get(Meeting, meeting_id)
        if meeting is None:
            return None
        meeting.status = "ended"
        meeting.summary = summary
        meeting.action_items = action_items
        meeting.ended_at = datetime.now(timezone.utc)
        session.add(meeting)
        await session.commit()
        await session.refresh(meeting)
        return meeting


async def meeting_to_response(meeting: Meeting) -> MeetingResponse:
    async with get_session_maker()() as session:
        result = await session.execute(
            select(ChatMessage).where(ChatMessage.meeting_id == meeting.id).order_by(ChatMessage.created_at)
        )
        messages = result.scalars().all()
    return MeetingResponse(
        id=meeting.id,
        title=meeting.title,
        status=meeting.status,
        transcript=meeting.transcript,
        summary=meeting.summary,
        action_items=meeting.action_items,
        audio_available=meeting.audio_data is not None,
        messages=[
            ChatMessageResponse(id=message.id, role=message.role, content=message.content, created_at=message.created_at)
            for message in messages
        ],
        created_at=meeting.created_at,
        ended_at=meeting.ended_at,
    )


async def run_coach_agent(prompt: str) -> str:
    from agent.main import agent

    result = await agent.run(prompt)
    return result.text


def parse_coach_summary(raw: str) -> tuple[str, list[str]]:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return raw, []
    if isinstance(data, dict) and isinstance(data.get("summary"), str) and isinstance(data.get("action_items"), list):
        return data["summary"], [str(item) for item in data["action_items"]]
    return raw, []
