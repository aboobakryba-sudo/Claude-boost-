from fastapi import APIRouter

from api._settings import SettingsStatus, get_settings_status
from api.auth import CurrentUser

router = APIRouter()


@router.get("", response_model=SettingsStatus)
async def settings_status(user: CurrentUser) -> SettingsStatus:
    return await get_settings_status(user)
