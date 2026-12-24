from fastapi import APIRouter

from api._documents import DocumentSearchRequest, DocumentSearchResult, search_document_records
from api.auth import CurrentUser

router = APIRouter()


@router.post("", response_model=list[DocumentSearchResult])
async def search_documents(payload: DocumentSearchRequest, user: CurrentUser) -> list[DocumentSearchResult]:
    return await search_document_records(user.id, payload.query)
