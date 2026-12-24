from typing import Any, Literal, cast

from api.llm import LLMConfigurationError, ProviderSpec, _provider_from_mapping, configured_providers
from api.runtime_settings import (
    TRANSCRIPTION_PROVIDERS,
    RuntimeSettings,
    get_runtime_settings,
    save_runtime_settings,
    settings_admin_user_ids,
)
from api.auth import UserPrincipal
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

ProviderKind = Literal["openai_compatible", "mistral"]
TranscriptionProvider = Literal["voxtral", "faster-whisper"]


class ProviderSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    kind: ProviderKind = "openai_compatible"
    base_url: str | None = Field(default=None, max_length=2000)
    model: str | None = Field(default=None, max_length=200)
    api_key_env: str | None = Field(default=None, max_length=100)
    enabled: bool = True
    timeout_seconds: float | None = Field(default=None, gt=0, le=60)
    max_tokens: int | None = Field(default=None, gt=0, le=4000)
    input_cost_per_million: float | None = Field(default=None, ge=0)
    output_cost_per_million: float | None = Field(default=None, ge=0)
    cost_currency: str = Field(default="USD", min_length=3, max_length=3)


class SettingsPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    demo_mode: bool = False
    llm_providers: list[ProviderSettings] = Field(default_factory=list)
    transcription_provider: TranscriptionProvider = "voxtral"
    faster_whisper_model: str = Field(default="base", min_length=1, max_length=200)
    faster_whisper_device: str = Field(default="cpu", min_length=1, max_length=30)
    faster_whisper_compute_type: str = Field(default="int8", min_length=1, max_length=30)
    faster_whisper_model_dir: str = Field(default="", max_length=500)


class SettingsStatus(BaseModel):
    demo_mode: bool
    transcription_provider: str
    can_manage_settings: bool


class ProviderTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: ProviderSettings
    allow_external_call: bool = False


class ProviderTestResponse(BaseModel):
    success: bool
    external_call: bool
    provider: str
    upstream_provider: str | None = None
    latency_ms: float | None = None
    cost_amount: float | None = None
    cost_currency: str | None = None
    cost_note: str


def _mapping(provider: ProviderSettings) -> dict[str, Any]:
    return provider.model_dump(exclude_none=True)


def _runtime_from_payload(payload: SettingsPayload) -> RuntimeSettings:
    if payload.faster_whisper_device not in {"cpu", "cuda", "auto"}:
        raise ValueError("faster_whisper_device must be cpu, cuda or auto")
    if payload.faster_whisper_compute_type not in {"int8", "float16", "int8_float16", "float32"}:
        raise ValueError("faster_whisper_compute_type is not supported")
    providers: list[dict[str, Any]] = []
    for provider in payload.llm_providers:
        mapping = _mapping(provider)
        try:
            _provider_from_mapping(mapping)
        except LLMConfigurationError as error:
            raise ValueError(str(error)) from error
        providers.append(mapping)
    return RuntimeSettings(
        demo_mode=payload.demo_mode,
        providers=providers,
        transcription_provider=payload.transcription_provider,
        faster_whisper_model=payload.faster_whisper_model,
        faster_whisper_device=payload.faster_whisper_device,
        faster_whisper_compute_type=payload.faster_whisper_compute_type,
        faster_whisper_model_dir=payload.faster_whisper_model_dir,
    )


def _provider_mapping(spec: ProviderSpec) -> dict[str, Any]:
    values = {
        "name": spec.name,
        "kind": spec.kind,
        "base_url": spec.base_url,
        "model": spec.model,
        "api_key_env": spec.api_key_env,
        "enabled": spec.enabled,
        "timeout_seconds": spec.timeout_seconds,
        "max_tokens": spec.max_tokens,
        "input_cost_per_million": spec.input_cost_per_million,
        "output_cost_per_million": spec.output_cost_per_million,
        "cost_currency": spec.cost_currency,
    }
    return {key: value for key, value in values.items() if value is not None}


def _settings_from_runtime(runtime: RuntimeSettings) -> SettingsPayload:
    if runtime.providers is None:
        mappings = [_provider_mapping(spec) for spec in configured_providers()]
    else:
        mappings = runtime.providers
    providers = []
    for mapping in mappings:
        _provider_from_mapping(mapping)
        providers.append(ProviderSettings.model_validate(mapping))
    if runtime.transcription_provider not in TRANSCRIPTION_PROVIDERS:
        raise ValueError("Unsupported transcription provider")
    return SettingsPayload(
        demo_mode=runtime.demo_mode,
        llm_providers=providers,
        transcription_provider=cast(TranscriptionProvider, runtime.transcription_provider),
        faster_whisper_model=runtime.faster_whisper_model,
        faster_whisper_device=runtime.faster_whisper_device,
        faster_whisper_compute_type=runtime.faster_whisper_compute_type,
        faster_whisper_model_dir=runtime.faster_whisper_model_dir,
    )


async def get_settings_payload() -> SettingsPayload:
    return _settings_from_runtime(await get_runtime_settings())


async def update_settings_payload(payload: SettingsPayload) -> SettingsPayload:
    runtime = _runtime_from_payload(payload)
    await save_runtime_settings(runtime)
    return payload


async def get_settings_status(user: UserPrincipal) -> SettingsStatus:
    runtime = await get_runtime_settings()
    return SettingsStatus(
        demo_mode=runtime.demo_mode,
        transcription_provider=runtime.transcription_provider,
        can_manage_settings=user.id in settings_admin_user_ids(),
    )


def require_settings_admin(user: UserPrincipal) -> None:
    if user.id not in settings_admin_user_ids():
        raise HTTPException(status_code=403, detail="Settings administration required")
