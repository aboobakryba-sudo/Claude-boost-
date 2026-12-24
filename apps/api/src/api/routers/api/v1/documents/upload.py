import asyncio
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile

from api._documents import DocumentResponse, create_document_record
from api.auth import CurrentUser
from api.document_parsing import MAX_UPLOAD_BYTES, DocumentParseError, extract_document_text

router = APIRouter()


@router.post("", response_model=DocumentResponse, status_code=201)
async def upload_document(file: Annotated[UploadFile, File()], user: CurrentUser) -> DocumentResponse:
    name = Path(file.filename or "").name
    if not name or len(name) > 200:
        raise HTTPException(status_code=422, detail="Document name is required and must be at most 200 characters")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Document exceeds the 10 MB limit")
    try:
        content = await asyncio.to_thread(extract_document_text, name, data)
    except DocumentParseError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    document = await create_document_record(name, content, user.id)
    return DocumentResponse(id=document.id, name=document.name, content=document.content, created_at=document.created_at)
