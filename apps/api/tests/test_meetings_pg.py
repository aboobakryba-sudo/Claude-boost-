import os

import pytest
from db import dispose_engine, get_session_maker
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from conftest import build_app

pytestmark = pytest.mark.skipif(not os.getenv("RUN_PG_CONTRACT"), reason="RUN_PG_CONTRACT is not set")


async def _clean_database() -> None:
    async with get_session_maker()() as session:
        for table in ("chat_messages", "transcript_segments", "meetings"):
            await session.execute(text(f"DELETE FROM {table}"))
        await session.commit()
    await dispose_engine()


@pytest.mark.asyncio
async def test_meeting_api_with_postgres() -> None:
    await _clean_database()
    transport = ASGITransport(app=build_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post("/api/v1/meetings", json={"title": "Réunion test"})
        assert created.status_code == 201
        meeting = created.json()
        meeting_id = meeting["id"]

        uploaded = await client.post(
            f"/api/v1/meetings/{meeting_id}/audio",
            content=b"audio-bytes",
            headers={"content-type": "audio/webm"},
        )
        assert uploaded.status_code == 200
        assert uploaded.json()["audio_available"] is True

        detail = await client.get(f"/api/v1/meetings/{meeting_id}")
        assert detail.status_code == 200
        assert detail.json()["title"] == "Réunion test"
        assert detail.json()["audio_available"] is True

        downloaded = await client.get(f"/api/v1/meetings/{meeting_id}/audio")
        assert downloaded.status_code == 200
        assert downloaded.content == b"audio-bytes"

        listed = await client.get("/api/v1/meetings")
        assert listed.status_code == 200
        assert any(item["id"] == meeting_id for item in listed.json())
    await _clean_database()
