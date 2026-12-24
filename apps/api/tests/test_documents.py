from uuid import uuid4

import pytest
from api import _documents
from api._documents import search_document_records
from api.auth import UserPrincipal, get_current_user
from db.models.document import Document
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

from conftest import build_app


@pytest.mark.asyncio
async def test_document_search_is_local_scoped_and_ranked(monkeypatch: pytest.MonkeyPatch) -> None:
    matching = Document(
        owner_id="user-a",
        name="Planning QHSE",
        content="Le planning de sécurité ferroviaire est validé.",
    )
    other = Document(owner_id="user-a", name="Notes", content="Aucune correspondance.")

    async def documents(owner_id: str) -> list[Document]:
        assert owner_id == "user-a"
        return [other, matching]

    monkeypatch.setattr(_documents, "list_document_records", documents)
    results = await search_document_records("user-a", "sécurité planning")

    assert len(results) == 1
    assert results[0].document_id == matching.id
    assert results[0].score >= 2
    assert "planning" in results[0].excerpt.casefold()


@pytest.mark.asyncio
async def test_document_search_returns_source_location(monkeypatch: pytest.MonkeyPatch) -> None:
    document = Document(
        owner_id="user-a",
        name="Analyse PDF",
        content="[Page 2]\nLe risque ferroviaire est identifié.",
    )

    async def documents(owner_id: str) -> list[Document]:
        assert owner_id == "user-a"
        return [document]

    monkeypatch.setattr(_documents, "list_document_records", documents)

    results = await search_document_records("user-a", "risque ferroviaire")

    assert results[0].location == "Page 2"


def test_document_routes_are_registered() -> None:
    from api.main import app

    paths = {context.path for context in iter_route_contexts(app.routes)}
    assert "/api/v1/documents" in paths
    assert "/api/v1/documents/search" in paths
    assert "/api/v1/documents/upload" in paths
    assert "/api/v1/documents/{document_id}" in paths


def test_document_routes_reject_anonymous_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    from api import auth

    monkeypatch.setattr(auth, "caller_credentials", lambda: None)
    document_id = uuid4()
    with TestClient(build_app()) as client:
        assert client.get("/api/v1/documents").status_code == 401
        assert client.post("/api/v1/documents", json={"name": "Note", "content": "Contenu"}).status_code == 401
        assert client.post("/api/v1/documents/search", json={"query": "note"}).status_code == 401
        assert client.post(
            "/api/v1/documents/upload", files={"file": ("note.txt", b"Contenu", "text/plain")}
        ).status_code == 401
        assert client.get(f"/api/v1/documents/{document_id}").status_code == 401
        assert client.delete(f"/api/v1/documents/{document_id}").status_code == 401


def test_document_upload_extracts_and_scopes_the_owner(monkeypatch: pytest.MonkeyPatch) -> None:
    from api.routers.api.v1.documents import upload

    captured: dict[str, str] = {}

    async def create(name: str, content: str, owner_id: str) -> Document:
        captured.update(name=name, content=content, owner_id=owner_id)
        return Document(name=name, content=content, owner_id=owner_id)

    monkeypatch.setattr(upload, "create_document_record", create)
    app = build_app()
    app.dependency_overrides[get_current_user] = lambda: UserPrincipal(id="user-a")

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/documents/upload",
            files={"file": ("note.txt", "Contenu professionnel".encode(), "text/plain")},
        )

    assert response.status_code == 201
    assert captured == {"name": "note.txt", "content": "Contenu professionnel", "owner_id": "user-a"}
