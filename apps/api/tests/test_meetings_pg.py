import asyncio
import os
from collections.abc import Iterator

import pytest
from db import dispose_engine, get_session_maker
from fastapi.testclient import TestClient
from sqlalchemy import text

from conftest import build_app

pytestmark = pytest.mark.skipif(not os.getenv("RUN_PG_CONTRACT"), reason="RUN_PG_CONTRACT is not set")


async def _clean_database() -> None:
    async with get_session_maker()() as session:
        for table in ("chat_messages", "transcript_segments", "meetings"):
            await session.execute(text(f"DELETE FROM {table}"))
        await session.commit()
    await dispose_engine()


@pytest.fixture
def pg_client() -> Iterator[TestClient]:
    asyncio.run(_clean_database())
    with TestClient(build_app()) as client:
        yield client
    asyncio.run(_clean_database())


def test_meeting_api_with_postgres(pg_client: TestClient) -> None:
    created = pg_client.post("/api/v1/meetings", json={"title": "Réunion test"})
    assert created.status_code == 201
    meeting = created.json()
    meeting_id = meeting["id"]

    uploaded = pg_client.post(
        f"/api/v1/meetings/{meeting_id}/audio",
        content=b"audio-bytes",
        headers={"content-type": "audio/webm"},
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["audio_available"] is True

    detail = pg_client.get(f"/api/v1/meetings/{meeting_id}")
    assert detail.status_code == 200
    assert detail.json()["title"] == "Réunion test"
    assert detail.json()["audio_available"] is True

    downloaded = pg_client.get(f"/api/v1/meetings/{meeting_id}/audio")
    assert downloaded.status_code == 200
    assert downloaded.content == b"audio-bytes"

    listed = pg_client.get("/api/v1/meetings")
    assert listed.status_code == 200
    assert any(item["id"] == meeting_id for item in listed.json())
