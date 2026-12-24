from fastapi import APIRouter

from api._documents import DocumentCreate, DocumentResponse, DocumentSummary, create_document_record, list_document_records
from api.auth import CurrentUser

router = APIRouter()


@router.post("", response_model=DocumentResponse, status_code=201)
async def create_document(payload: DocumentCreate, user: CurrentUser) -> DocumentResponse:
    document = await create_document_record(payload.name, payload.content, user.id)
    return DocumentResponse(
        id=document.id,
        name=document.name,
        content=document.content,
        created_at=document.created_at,
    )


@router.get("", response_model=list[DocumentSummary])
async def list_documents(user: CurrentUser) -> list[DocumentSummary]:
    documents = await list_document_records(user.id)
    return [
        DocumentSummary(id=document.id, name=document.name, created_at=document.created_at)
        for document in documents
    ]
