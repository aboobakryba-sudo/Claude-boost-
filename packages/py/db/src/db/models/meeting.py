from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import JSON, Column, DateTime, LargeBinary, Text
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Meeting(SQLModel, table=True):
    __tablename__ = "meetings"

    id: UUID = Field(primary_key=True, default_factory=uuid4)
    owner_id: str = Field(index=True, max_length=255)
    title: str = Field(max_length=200)
    coaching_profile: str = Field(default="general", max_length=30)
    recording_consent: bool = Field(default=False)
    consent_given_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True)))
    status: str = Field(default="recording", max_length=20)
    transcript: str = Field(default="", sa_column=Column(Text, nullable=False))
    summary: str | None = Field(default=None, sa_column=Column(Text))
    action_items: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    audio_data: bytes | None = Field(default=None, sa_column=Column(LargeBinary))
    audio_content_type: str | None = Field(default=None, max_length=100)
    created_at: datetime = Field(default_factory=utcnow, sa_column=Column(DateTime(timezone=True), nullable=False))
    ended_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True)))
