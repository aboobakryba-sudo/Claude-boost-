import os

import pytest
from api.auth import UserPrincipal, get_current_user
from db import dispose_engine, get_session_maker
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from starlette.requests import HTTPConnection

from conftest import build_app

pytestmark = pytest.mark.skipif(not os.getenv("RUN_PG_CONTRACT"), reason="RUN_PG_CONTRACT is not set")


def _test_user(connection: HTTPConnection) -> UserPrincipal:
    return UserPrincipal(id=connection.headers.get("x-test-user", "user-a"))


def _app():
    app = build_app()
    app.dependency_overrides[get_current_user] = _test_user
    return app


async def _clean_database() -> None:
    async with get_session_maker()() as session:
        for table in ("documents", "chat_messages", "transcript_segments", "meetings"):
            await session.execute(text(f"DELETE FROM {table}"))
        await session.commit()
    await dispose_engine()


@pytest.mark.asyncio
async def test_meeting_api_isolates_users_with_postgres() -> None:
    await _clean_database()
    owner = {"x-test-user": "user-a"}
    other = {"x-test-user": "user-b"}
    try:
        transport = ASGITransport(app=_app())
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            created = await client.post("/api/v1/meetings", json={"title": "Réunion test"}, headers=owner)
            assert created.status_code == 201
            meeting = created.json()
            meeting_id = meeting["id"]

            uploaded = await client.post(
                f"/api/v1/meetings/{meeting_id}/audio",
                content=b"audio-bytes",
                headers={**owner, "content-type": "audio/webm"},
            )
            assert uploaded.status_code == 200
            assert uploaded.json()["audio_available"] is True

            detail = await client.get(f"/api/v1/meetings/{meeting_id}", headers=owner)
            assert detail.status_code == 200
            assert detail.json()["title"] == "Réunion test"
            assert detail.json()["audio_available"] is True

            downloaded = await client.get(f"/api/v1/meetings/{meeting_id}/audio", headers=owner)
            assert downloaded.status_code == 200
            assert downloaded.content == b"audio-bytes"

            listed = await client.get("/api/v1/meetings", headers=owner)
            assert listed.status_code == 200
            assert [item["id"] for item in listed.json()] == [meeting_id]
            assert (await client.get("/api/v1/meetings", headers=other)).json() == []

            assert (await client.get(f"/api/v1/meetings/{meeting_id}", headers=other)).status_code == 404
            assert (
                await client.get(f"/api/v1/meetings/{meeting_id}/audio", headers=other)
            ).status_code == 404
            assert (
                await client.post(
                    f"/api/v1/meetings/{meeting_id}/audio", content=b"not-allowed", headers=other
                )
            ).status_code == 404
            assert (
                await client.post(
                    f"/api/v1/meetings/{meeting_id}/chat", json={"message": "not allowed"}, headers=other
                )
            ).status_code == 404
            assert (await client.post(f"/api/v1/meetings/{meeting_id}/end", headers=other)).status_code == 404

            other_created = await client.post(
                "/api/v1/meetings", json={"title": "Réunion autre utilisateur"}, headers=other
            )
            assert other_created.status_code == 201
            assert (await client.get("/api/v1/meetings", headers=other)).json()[0]["id"] == other_created.json()["id"]
            assert [item["id"] for item in (await client.get("/api/v1/meetings", headers=owner)).json()] == [meeting_id]

            document = await client.post(
                "/api/v1/documents",
                json={"name": "Planning QHSE", "content": "Le planning de sécurité ferroviaire est validé."},
                headers=owner,
            )
            assert document.status_code == 201
            document_id = document.json()["id"]
            search = await client.post(
                "/api/v1/documents/search", json={"query": "sécurité planning"}, headers=owner
            )
            assert search.status_code == 200
            assert [item["document_id"] for item in search.json()] == [document_id]
            assert (await client.post(
                "/api/v1/documents/search", json={"query": "sécurité"}, headers=other
            )).json() == []
            assert (await client.get(f"/api/v1/documents/{document_id}", headers=other)).status_code == 404
            assert (await client.delete(f"/api/v1/documents/{document_id}", headers=other)).status_code == 404
            assert (await client.delete(f"/api/v1/documents/{document_id}", headers=owner)).status_code == 204
            assert (await client.get(f"/api/v1/documents/{document_id}", headers=owner)).status_code == 404

            assert (await client.delete(f"/api/v1/meetings/{meeting_id}", headers=owner)).status_code == 204
            assert (await client.get(f"/api/v1/meetings/{meeting_id}", headers=owner)).status_code == 404
    finally:
        await _clean_database()
