from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Response

from api._documents import DocumentResponse, delete_document_record, get_document_record
from api.auth import CurrentUser

router = APIRouter()


@router.get("", response_model=DocumentResponse)
async def get_document(document_id: Annotated[UUID, Path()], user: CurrentUser) -> DocumentResponse:
    document = await get_document_record(document_id, user.id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentResponse(
        id=document.id,
        name=document.name,
        content=document.content,
        created_at=document.created_at,
    )


@router.delete("", status_code=204)
async def delete_document(document_id: Annotated[UUID, Path()], user: CurrentUser) -> Response:
    deleted = await delete_document_record(document_id, user.id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found")
    return Response(status_code=204)
