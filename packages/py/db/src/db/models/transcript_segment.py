from uuid import UUID, uuid4

from sqlalchemy import Column, Text
from sqlmodel import Field, SQLModel


class TranscriptSegment(SQLModel, table=True):
    __tablename__ = "transcript_segments"

    id: UUID = Field(primary_key=True, default_factory=uuid4)
    meeting_id: UUID = Field(index=True)
    speaker_id: str | None = Field(default=None, max_length=50)
    text: str = Field(sa_column=Column(Text, nullable=False))
    start_s: float = Field(default=0)
    end_s: float = Field(default=0)
    position: int = Field(default=0)
