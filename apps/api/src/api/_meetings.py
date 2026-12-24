import asyncio
import json
import re
import time
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timezone
from uuid import UUID

from api._documents import DocumentReference
from api.coaching import (
    ASSESSMENT_PROFILES,
    ASSESSMENT_SECTIONS,
    CoachingProfile,
    CoachingSuggestion,
    generate_suggestion,
    live_coaching_prompt,
    local_assessment_payload,
    parse_live_suggestion,
)
from api.llm import CoachResult, run_llm, run_llm_with_fallback
from db import get_session_maker
from db.models.chat_message import ChatMessage
from db.models.meeting import Meeting
from db.models.transcript_segment import TranscriptSegment
from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select
from env.coaching import env as coaching_env


class MeetingCreate(BaseModel):
    title: str = Field(default="Réunion", max_length=200)
    coaching_profile: CoachingProfile = "general"
    consent_given: bool = False


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class AssessmentResponse(BaseModel):
    facts: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)
    hypotheses: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class ProviderTelemetry(BaseModel):
    provider: str
    upstream_provider: str | None = None
    latency_ms: float | None = None
    cost_amount: float | None = None
    cost_currency: str | None = None
    cost_note: str
    fallback: bool = False


class ChatResponse(BaseModel):
    content: str
    sources: list[DocumentReference] = Field(default_factory=list)
    assessment: AssessmentResponse | None = None
    telemetry: ProviderTelemetry | None = None


class ChatMessageResponse(BaseModel):
    id: UUID
    role: str
    content: str
    created_at: datetime


class MeetingResponse(BaseModel):
    id: UUID
    title: str
    coaching_profile: str = "general"
    recording_consent: bool = False
    status: str
    transcript: str
    summary: str | None = None
    action_items: list[str] = Field(default_factory=list)
    assessment: AssessmentResponse | None = None
    audio_available: bool = False
    messages: list[ChatMessageResponse] = Field(default_factory=list)
    created_at: datetime
    ended_at: datetime | None = None


async def _owned_meeting(session: AsyncSession, meeting_id: UUID, owner_id: str) -> Meeting | None:
    result = await session.execute(
        select(Meeting).where(col(Meeting.id) == meeting_id, col(Meeting.owner_id) == owner_id)
    )
    return result.scalar_one_or_none()


async def create_meeting_record(
    title: str,
    owner_id: str,
    *,
    coaching_profile: CoachingProfile = "general",
    consent_given: bool = False,
) -> Meeting:
    async with get_session_maker()() as session:
        meeting = Meeting(
            title=title,
            owner_id=owner_id,
            coaching_profile=coaching_profile,
            recording_consent=consent_given,
            consent_given_at=datetime.now(timezone.utc) if consent_given else None,
        )
        session.add(meeting)
        await session.commit()
        await session.refresh(meeting)
        return meeting


async def list_meeting_records(owner_id: str) -> list[Meeting]:
    async with get_session_maker()() as session:
        result = await session.execute(
            select(Meeting).where(col(Meeting.owner_id) == owner_id).order_by(col(Meeting.created_at).desc())
        )
        return list(result.scalars().all())


async def get_meeting_record(meeting_id: UUID, owner_id: str) -> Meeting | None:
    async with get_session_maker()() as session:
        return await _owned_meeting(session, meeting_id, owner_id)


async def list_recent_meeting_records(owner_id: str, *, limit: int = 4) -> list[Meeting]:
    async with get_session_maker()() as session:
        result = await session.execute(
            select(Meeting)
            .where(col(Meeting.owner_id) == owner_id)
            .order_by(col(Meeting.created_at).desc())
            .limit(limit)
        )
        return list(result.scalars().all())


async def delete_meeting_record(meeting_id: UUID, owner_id: str) -> bool:
    async with get_session_maker()() as session:
        meeting = await _owned_meeting(session, meeting_id, owner_id)
        if meeting is None:
            return False
        await session.execute(delete(ChatMessage).where(col(ChatMessage.meeting_id) == meeting_id))
        await session.execute(delete(TranscriptSegment).where(col(TranscriptSegment.meeting_id) == meeting_id))
        await session.delete(meeting)
        await session.commit()
        return True


async def set_meeting_transcript(meeting_id: UUID, owner_id: str, transcript: str) -> Meeting | None:
    async with get_session_maker()() as session:
        meeting = await _owned_meeting(session, meeting_id, owner_id)
        if meeting is None:
            return None
        meeting.transcript = transcript
        session.add(meeting)
        await session.commit()
        await session.refresh(meeting)
        return meeting


async def add_transcript_segment(
    meeting_id: UUID,
    owner_id: str,
    *,
    speaker_id: str | None,
    text: str,
    start_s: float,
    end_s: float,
    position: int,
) -> bool:
    async with get_session_maker()() as session:
        if await _owned_meeting(session, meeting_id, owner_id) is None:
            return False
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
        return True


async def list_transcript_segments(meeting_id: UUID, owner_id: str, *, limit: int = 8) -> list[TranscriptSegment]:
    async with get_session_maker()() as session:
        result = await session.execute(
            select(TranscriptSegment)
            .join(Meeting, col(TranscriptSegment.meeting_id) == col(Meeting.id))
            .where(col(TranscriptSegment.meeting_id) == meeting_id, col(Meeting.owner_id) == owner_id)
            .order_by(col(TranscriptSegment.position).desc())
            .limit(limit)
        )
        return list(reversed(result.scalars().all()))


async def save_meeting_audio(
    meeting_id: UUID, owner_id: str, data: bytes, content_type: str
) -> Meeting | None:
    async with get_session_maker()() as session:
        meeting = await _owned_meeting(session, meeting_id, owner_id)
        if meeting is None:
            return None
        meeting.audio_data = data
        meeting.audio_content_type = content_type
        session.add(meeting)
        await session.commit()
        await session.refresh(meeting)
        return meeting


async def add_chat_record(meeting_id: UUID, owner_id: str, role: str, content: str) -> ChatMessage | None:
    async with get_session_maker()() as session:
        if await _owned_meeting(session, meeting_id, owner_id) is None:
            return None
        message = ChatMessage(meeting_id=meeting_id, role=role, content=content)
        session.add(message)
        await session.commit()
        await session.refresh(message)
        return message


async def finalize_meeting_record(
    meeting_id: UUID,
    owner_id: str,
    *,
    summary: str,
    action_items: list[str],
) -> Meeting | None:
    async with get_session_maker()() as session:
        meeting = await _owned_meeting(session, meeting_id, owner_id)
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


def parse_assessment_markdown(content: str | None, profile: str) -> AssessmentResponse | None:
    if not content or profile not in ASSESSMENT_PROFILES:
        return None
    values: dict[str, list[str]] = {}
    for key, heading in ASSESSMENT_SECTIONS:
        match = re.search(
            rf"^#{{1,6}}\s+{re.escape(heading)}\s*$(.*?)(?=^#{{1,6}}\s+|\Z)",
            content,
            flags=re.IGNORECASE | re.MULTILINE | re.DOTALL,
        )
        if match is None:
            return None
        items = []
        for line in match.group(1).splitlines():
            item = line.strip().lstrip("-•*").strip()
            if item:
                items.append(item)
        values[key] = items
    return AssessmentResponse(**values)


async def meeting_to_response(meeting: Meeting, owner_id: str) -> MeetingResponse:
    if meeting.owner_id != owner_id:
        raise PermissionError("Meeting owner mismatch")
    async with get_session_maker()() as session:
        result = await session.execute(
            select(ChatMessage)
            .join(Meeting, col(ChatMessage.meeting_id) == col(Meeting.id))
            .where(col(ChatMessage.meeting_id) == meeting.id, col(Meeting.owner_id) == owner_id)
            .order_by(col(ChatMessage.created_at))
        )
        messages = result.scalars().all()
    return MeetingResponse(
        id=meeting.id,
        title=meeting.title,
        coaching_profile=meeting.coaching_profile,
        recording_consent=meeting.recording_consent,
        status=meeting.status,
        transcript=meeting.transcript,
        summary=meeting.summary,
        action_items=meeting.action_items,
        assessment=parse_assessment_markdown(meeting.summary, meeting.coaching_profile),
        audio_available=meeting.audio_data is not None,
        messages=[
            ChatMessageResponse(id=message.id, role=message.role, content=message.content, created_at=message.created_at)
            for message in messages
        ],
        created_at=meeting.created_at,
        ended_at=meeting.ended_at,
    )


def provider_telemetry(result: CoachResult) -> ProviderTelemetry:
    return ProviderTelemetry(
        provider=result.provider,
        upstream_provider=result.upstream_provider,
        latency_ms=result.latency_ms,
        cost_amount=result.cost_amount,
        cost_currency=result.cost_currency,
        cost_note=result.cost_note,
        fallback=result.fallback,
    )


async def run_coach_agent_result(
    prompt: str, *, fallback: Callable[[], str] | None = None
) -> CoachResult:
    return await run_llm_with_fallback(prompt, fallback)


async def run_coach_agent(prompt: str, *, fallback: Callable[[], str] | None = None) -> str:
    result = await run_coach_agent_result(prompt, fallback=fallback)
    return result.content


async def generate_live_suggestion(
    segments: list[TranscriptSegment], profile: str
) -> CoachingSuggestion | None:
    started = time.perf_counter()
    try:
        result = await asyncio.wait_for(
            run_llm(live_coaching_prompt(segments, profile)),
            timeout=coaching_env.coach_llm_timeout_seconds,
        )
        suggestion = parse_live_suggestion(
            result.content,
            result.provider,
            require_assessment=profile in ASSESSMENT_PROFILES,
        )
        if suggestion is None:
            return None
        return replace(
            suggestion,
            latency_ms=result.latency_ms,
            cost_amount=result.cost_amount,
            cost_currency=result.cost_currency,
            cost_note=result.cost_note,
            upstream_provider=result.upstream_provider,
        )
    except Exception:
        fallback = generate_suggestion(segments, profile)
        if fallback is None:
            return None
        return CoachingSuggestion(
            kind=fallback.kind,
            text=fallback.text,
            source="local_rules",
            fallback=True,
            assessment=local_assessment_payload(profile, segments),
            latency_ms=round((time.perf_counter() - started) * 1000, 1),
            cost_amount=None,
            cost_currency=None,
            cost_note="secours local ; coût d’un éventuel appel externe non estimé",
        )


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
