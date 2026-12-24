import re
import unicodedata
from datetime import datetime
from uuid import UUID

from db import get_session_maker
from db.models.document import Document
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select


class DocumentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=200000)


class DocumentSummary(BaseModel):
    id: UUID
    name: str
    created_at: datetime


class DocumentResponse(DocumentSummary):
    content: str


class DocumentSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)


class DocumentSearchResult(BaseModel):
    document_id: UUID
    name: str
    excerpt: str
    score: int
    location: str | None = None


class DocumentReference(BaseModel):
    document_id: UUID
    name: str
    excerpt: str
    location: str | None = None


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(character for character in decomposed if not unicodedata.combining(character))


def _query_tokens(query: str) -> list[str]:
    tokens = [token for token in re.findall(r"[\w]+", _normalize(query)) if len(token) >= 2]
    return tokens or [_normalize(query).strip()]


def _match_position(content: str, query: str) -> int:
    folded = content.casefold()
    position = folded.find(query.casefold())
    if position < 0:
        for token in _query_tokens(query):
            position = folded.find(token.casefold())
            if position >= 0:
                break
    return max(0, position)


def _excerpt(content: str, query: str) -> str:
    position = _match_position(content, query)
    start = max(0, position - 120)
    end = min(len(content), position + 240)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(content) else ""
    return prefix + content[start:end].strip() + suffix


def _location(content: str, query: str) -> str | None:
    position = _match_position(content, query)
    markers = list(re.finditer(r"\[(?:Page|Slide|Paragraphe|Tableau)\s+\d+\]", content[:position], re.IGNORECASE))
    return markers[-1].group(0)[1:-1] if markers else None


async def _owned_document(session: AsyncSession, document_id: UUID, owner_id: str) -> Document | None:
    result = await session.execute(
        select(Document).where(col(Document.id) == document_id, col(Document.owner_id) == owner_id)
    )
    return result.scalar_one_or_none()


async def create_document_record(name: str, content: str, owner_id: str) -> Document:
    async with get_session_maker()() as session:
        document = Document(name=name, content=content, owner_id=owner_id)
        session.add(document)
        await session.commit()
        await session.refresh(document)
        return document


async def list_document_records(owner_id: str) -> list[Document]:
    async with get_session_maker()() as session:
        result = await session.execute(
            select(Document).where(col(Document.owner_id) == owner_id).order_by(col(Document.created_at).desc())
        )
        return list(result.scalars().all())


async def get_document_record(document_id: UUID, owner_id: str) -> Document | None:
    async with get_session_maker()() as session:
        return await _owned_document(session, document_id, owner_id)


async def delete_document_record(document_id: UUID, owner_id: str) -> bool:
    async with get_session_maker()() as session:
        document = await _owned_document(session, document_id, owner_id)
        if document is None:
            return False
        await session.delete(document)
        await session.commit()
        return True


async def search_document_records(owner_id: str, query: str, *, limit: int = 5) -> list[DocumentSearchResult]:
    documents = await list_document_records(owner_id)
    tokens = _query_tokens(query)
    matches: list[DocumentSearchResult] = []
    for document in documents:
        normalized = _normalize(document.content)
        score = sum(normalized.count(token) for token in tokens if token)
        if score <= 0:
            continue
        matches.append(
            DocumentSearchResult(
                document_id=document.id,
                name=document.name,
                excerpt=_excerpt(document.content, query),
                score=score,
                location=_location(document.content, query),
            )
        )
    matches.sort(key=lambda match: (-match.score, match.name.casefold()))
    return matches[:limit]
