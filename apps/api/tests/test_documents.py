from uuid import uuid4

import pytest
from api import _documents
from api._documents import search_document_records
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


def test_document_routes_are_registered() -> None:
    from api.main import app

    paths = {context.path for context in iter_route_contexts(app.routes)}
    assert "/api/v1/documents" in paths
    assert "/api/v1/documents/search" in paths
    assert "/api/v1/documents/{document_id}" in paths


def test_document_routes_reject_anonymous_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    from api import auth

    monkeypatch.setattr(auth, "caller_credentials", lambda: None)
    document_id = uuid4()
    with TestClient(build_app()) as client:
        assert client.get("/api/v1/documents").status_code == 401
        assert client.post("/api/v1/documents", json={"name": "Note", "content": "Contenu"}).status_code == 401
        assert client.post("/api/v1/documents/search", json={"query": "note"}).status_code == 401
        assert client.get(f"/api/v1/documents/{document_id}").status_code == 401
        assert client.delete(f"/api/v1/documents/{document_id}").status_code == 401
