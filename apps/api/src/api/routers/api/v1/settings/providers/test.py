import os

from fastapi import APIRouter, HTTPException

from api._settings import (
    ProviderTestRequest,
    ProviderTestResponse,
    require_settings_admin,
)
from api.auth import CurrentUser
from api.llm import LLMConfigurationError, _provider_from_mapping, test_provider

router = APIRouter()


@router.post("", response_model=ProviderTestResponse)
async def test_settings_provider(payload: ProviderTestRequest, user: CurrentUser) -> ProviderTestResponse:
    require_settings_admin(user)
    try:
        spec = _provider_from_mapping(payload.provider.model_dump(exclude_none=True))
        if spec.api_key_env and not os.environ.get(spec.api_key_env):
            raise HTTPException(
                status_code=422,
                detail=f"Server secret {spec.api_key_env} is not configured",
            )
        if not payload.allow_external_call:
            return ProviderTestResponse(
                success=True,
                external_call=False,
                provider=spec.name,
                cost_note="configuration valid; no external call",
            )
        result = await test_provider(spec)
    except HTTPException:
        raise
    except (LLMConfigurationError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail="Provider test failed") from error
    return ProviderTestResponse(
        success=True,
        external_call=True,
        provider=result.provider,
        upstream_provider=result.upstream_provider,
        latency_ms=result.latency_ms,
        cost_amount=result.cost_amount,
        cost_currency=result.cost_currency,
        cost_note=result.cost_note,
    )
