from fastapi import APIRouter, HTTPException

from api._settings import (
    SettingsPayload,
    get_settings_payload,
    require_settings_admin,
    update_settings_payload,
)
from api.auth import CurrentUser
from api.llm import LLMConfigurationError

router = APIRouter()


@router.get("", response_model=SettingsPayload)
async def get_settings(user: CurrentUser) -> SettingsPayload:
    require_settings_admin(user)
    try:
        return await get_settings_payload()
    except (LLMConfigurationError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.put("", response_model=SettingsPayload)
async def put_settings(payload: SettingsPayload, user: CurrentUser) -> SettingsPayload:
    require_settings_admin(user)
    try:
        return await update_settings_payload(payload)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
