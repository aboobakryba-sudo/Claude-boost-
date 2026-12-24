import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from db import get_session_maker
from db.models.app_setting import AppSetting
from env.coaching import env as coaching_env
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import select

logger = logging.getLogger(__name__)

RUNTIME_SETTINGS_KEY = "runtime"
TRANSCRIPTION_PROVIDERS = frozenset({"voxtral", "faster-whisper"})


@dataclass(frozen=True)
class RuntimeSettings:
    demo_mode: bool
    providers: list[dict[str, Any]] | None
    transcription_provider: str
    faster_whisper_model: str
    faster_whisper_device: str
    faster_whisper_compute_type: str
    faster_whisper_model_dir: str


def environment_settings() -> RuntimeSettings:
    return RuntimeSettings(
        demo_mode=coaching_env.demo_mode,
        providers=None,
        transcription_provider=coaching_env.transcription_provider,
        faster_whisper_model=coaching_env.faster_whisper_model,
        faster_whisper_device=coaching_env.faster_whisper_device,
        faster_whisper_compute_type=coaching_env.faster_whisper_compute_type,
        faster_whisper_model_dir=coaching_env.faster_whisper_model_dir,
    )


def _settings_from_mapping(value: object) -> RuntimeSettings:
    if not isinstance(value, dict):
        raise ValueError("Runtime settings must be an object")
    demo_mode = value.get("demo_mode", False)
    if not isinstance(demo_mode, bool):
        raise ValueError("demo_mode must be boolean")
    providers = value.get("llm_providers")
    if providers is not None and not isinstance(providers, list):
        raise ValueError("llm_providers must be a list")
    return RuntimeSettings(
        demo_mode=demo_mode,
        providers=providers,
        transcription_provider=str(value.get("transcription_provider", "voxtral")),
        faster_whisper_model=str(value.get("faster_whisper_model", "base")),
        faster_whisper_device=str(value.get("faster_whisper_device", "cpu")),
        faster_whisper_compute_type=str(value.get("faster_whisper_compute_type", "int8")),
        faster_whisper_model_dir=str(value.get("faster_whisper_model_dir", "")),
    )


def _mapping_from_settings(settings: RuntimeSettings) -> dict[str, Any]:
    value: dict[str, Any] = {
        "demo_mode": settings.demo_mode,
        "transcription_provider": settings.transcription_provider,
        "faster_whisper_model": settings.faster_whisper_model,
        "faster_whisper_device": settings.faster_whisper_device,
        "faster_whisper_compute_type": settings.faster_whisper_compute_type,
        "faster_whisper_model_dir": settings.faster_whisper_model_dir,
    }
    if settings.providers is not None:
        value["llm_providers"] = settings.providers
    return value


async def load_runtime_settings() -> RuntimeSettings | None:
    try:
        async with get_session_maker()() as session:
            result = await session.execute(
                select(AppSetting).where(AppSetting.key == RUNTIME_SETTINGS_KEY)
            )
            row = result.scalar_one_or_none()
            if row is None:
                return None
            return _settings_from_mapping(row.value)
    except (SQLAlchemyError, OSError, ValueError, TypeError) as error:
        logger.warning("Runtime settings unavailable (%s); using environment defaults", type(error).__name__)
        return None


async def get_runtime_settings() -> RuntimeSettings:
    return await load_runtime_settings() or environment_settings()


async def save_runtime_settings(settings: RuntimeSettings) -> RuntimeSettings:
    async with get_session_maker()() as session:
        row = await session.get(AppSetting, RUNTIME_SETTINGS_KEY)
        if row is None:
            row = AppSetting(key=RUNTIME_SETTINGS_KEY, value=_mapping_from_settings(settings))
        else:
            row.value = _mapping_from_settings(settings)
            row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        await session.commit()
    return settings


def settings_admin_user_ids() -> set[str]:
    return {value.strip() for value in coaching_env.settings_admin_user_ids.split(",") if value.strip()}
