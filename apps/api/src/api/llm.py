import json
import logging
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx
from api.runtime_settings import get_runtime_settings
from env.coaching import env as coaching_env
from utils.mistral import caller_credentials_installed, mistral_credential_configured

logger = logging.getLogger(__name__)


class LLMConfigurationError(RuntimeError):
    pass


class NoLLMAvailable(RuntimeError):
    pass


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    kind: str = "openai_compatible"
    base_url: str | None = None
    model: str | None = None
    api_key_env: str | None = None
    timeout_seconds: float | None = None
    max_tokens: int | None = None
    enabled: bool = True
    input_cost_per_million: float | None = None
    output_cost_per_million: float | None = None
    cost_currency: str = "USD"


@dataclass(frozen=True)
class ProviderInvocation:
    content: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    response_cost_usd: float | None = None
    response_latency_ms: float | None = None
    upstream_provider: str | None = None


@dataclass(frozen=True)
class CoachResult:
    content: str
    provider: str
    fallback: bool = False
    latency_ms: float | None = None
    cost_amount: float | None = None
    cost_currency: str | None = None
    cost_note: str = "non estimé"
    upstream_provider: str | None = None


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise LLMConfigurationError(f"{field} must be a non-empty string")
    return value.strip()


def _number(value: object, field: str) -> float | None:
    if value is None:
        return None
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
        raise LLMConfigurationError(f"{field} must be a non-negative number")
    return float(value)


def _provider_from_mapping(item: object) -> ProviderSpec:
    if not isinstance(item, dict):
        raise LLMConfigurationError("Each provider entry must be an object")
    if "api_key" in item:
        raise LLMConfigurationError("Use api_key_env instead of putting a secret in provider configuration")
    name = _text(item.get("name", "provider"), "name")
    kind = _text(item.get("kind", "openai_compatible"), "kind")
    enabled = item.get("enabled", True)
    if not isinstance(enabled, bool):
        raise LLMConfigurationError("enabled must be boolean")
    input_cost = _number(item.get("input_cost_per_million"), "input_cost_per_million")
    output_cost = _number(item.get("output_cost_per_million"), "output_cost_per_million")
    cost_currency = _text(item.get("cost_currency", "USD"), "cost_currency").upper()
    if re.fullmatch(r"[A-Z]{3}", cost_currency) is None:
        raise LLMConfigurationError("cost_currency must be a three-letter code")
    if kind in {"mistral", "agent"}:
        return ProviderSpec(
            name=name,
            kind="mistral",
            enabled=enabled,
            input_cost_per_million=input_cost,
            output_cost_per_million=output_cost,
            cost_currency=cost_currency,
        )
    if kind != "openai_compatible":
        raise LLMConfigurationError(f"Unsupported provider kind: {kind}")
    base_url = _text(item.get("base_url"), "base_url")
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise LLMConfigurationError("base_url must be an HTTP(S) URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise LLMConfigurationError("base_url must not contain credentials, a query or a fragment")
    model = _text(item.get("model"), "model")
    api_key_env = item.get("api_key_env")
    if api_key_env is not None:
        api_key_env = _text(api_key_env, "api_key_env")
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", api_key_env) is None:
            raise LLMConfigurationError("api_key_env must be a valid environment variable name")
    timeout = item.get("timeout_seconds", coaching_env.coach_llm_timeout_seconds)
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not 0 < float(timeout) <= 60:
        raise LLMConfigurationError("timeout_seconds must be between 0 and 60")
    max_tokens = item.get("max_tokens", coaching_env.coach_llm_max_tokens)
    if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or not 0 < max_tokens <= 4000:
        raise LLMConfigurationError("max_tokens must be between 0 and 4000")
    return ProviderSpec(
        name=name,
        base_url=base_url,
        model=model,
        api_key_env=api_key_env,
        timeout_seconds=float(timeout),
        max_tokens=max_tokens,
        enabled=enabled,
        input_cost_per_million=input_cost,
        output_cost_per_million=output_cost,
        cost_currency=cost_currency,
    )


def configured_providers() -> list[ProviderSpec]:
    raw = coaching_env.coach_llm_providers.strip()
    if not raw:
        if mistral_credential_configured() or caller_credentials_installed():
            return [ProviderSpec(name="mistral", kind="mistral")]
        return []
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as error:
        raise LLMConfigurationError("COACH_LLM_PROVIDERS must contain a JSON array") from error
    if not isinstance(value, list):
        raise LLMConfigurationError("COACH_LLM_PROVIDERS must contain a JSON array")
    return [spec for spec in (_provider_from_mapping(item) for item in value) if spec.enabled]


async def configured_runtime_providers() -> list[ProviderSpec]:
    settings = await get_runtime_settings()
    if settings.providers is None:
        return configured_providers()
    return [
        spec
        for spec in (_provider_from_mapping(item) for item in settings.providers)
        if spec.enabled
    ]


def _chat_completions_url(base_url: str) -> str:
    normalized = base_url.rstrip("/")
    if normalized.endswith("/chat/completions"):
        return normalized
    return normalized + "/chat/completions"


def _content_text(content: object) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
        return "\n".join(parts).strip()
    return ""


def _response_content(payload: object) -> str:
    if not isinstance(payload, dict):
        raise RuntimeError("LLM response is not an object")
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise RuntimeError("LLM response has no choices")
    choice = choices[0]
    if not isinstance(choice, dict):
        raise RuntimeError("LLM response choice is invalid")
    message = choice.get("message")
    if isinstance(message, dict):
        content = _content_text(message.get("content"))
        if content:
            return content
    return _content_text(choice.get("text"))


def _usage_tokens(payload: object) -> tuple[int | None, int | None]:
    if not isinstance(payload, dict) or not isinstance(payload.get("usage"), dict):
        return None, None
    usage = payload["usage"]
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    return (
        prompt if isinstance(prompt, int) and not isinstance(prompt, bool) else None,
        completion if isinstance(completion, int) and not isinstance(completion, bool) else None,
    )


def _header_float(headers: httpx.Headers, name: str) -> float | None:
    value = headers.get(name)
    if value is None:
        return None
    try:
        parsed = float(value)
    except ValueError:
        return None
    return parsed if parsed >= 0 else None


def _header_int(headers: httpx.Headers, name: str) -> int | None:
    value = headers.get(name)
    if value is None:
        return None
    try:
        parsed = int(value)
    except ValueError:
        return None
    return parsed if parsed >= 0 else None


async def _run_openai_compatible_invocation(spec: ProviderSpec, prompt: str) -> ProviderInvocation:
    if spec.base_url is None or spec.model is None:
        raise LLMConfigurationError("OpenAI-compatible provider is incomplete")
    headers = {"Accept": "application/json"}
    if spec.api_key_env:
        api_key = os.environ.get(spec.api_key_env)
        if not api_key:
            raise LLMConfigurationError(f"Environment variable {spec.api_key_env} is not set")
        headers["Authorization"] = f"Bearer {api_key}"
    payload: dict[str, Any] = {
        "model": spec.model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
    }
    if spec.max_tokens is not None:
        payload["max_tokens"] = spec.max_tokens
    timeout = httpx.Timeout(spec.timeout_seconds or coaching_env.coach_llm_timeout_seconds)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        response = await client.post(_chat_completions_url(spec.base_url), headers=headers, json=payload)
        response.raise_for_status()
        response_payload = response.json()
        content = _response_content(response_payload)
        if not content:
            raise RuntimeError("LLM response has empty content")
        prompt_tokens, completion_tokens = _usage_tokens(response_payload)
        header_prompt_tokens = _header_int(response.headers, "x-omniroute-tokens-in")
        header_completion_tokens = _header_int(response.headers, "x-omniroute-tokens-out")
        prompt_tokens = header_prompt_tokens if header_prompt_tokens is not None else prompt_tokens
        completion_tokens = (
            header_completion_tokens if header_completion_tokens is not None else completion_tokens
        )
        return ProviderInvocation(
            content=content,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            response_cost_usd=_header_float(response.headers, "x-omniroute-response-cost"),
            response_latency_ms=_header_float(response.headers, "x-omniroute-latency-ms"),
            upstream_provider=response.headers.get("x-omniroute-provider"),
        )


async def _run_openai_compatible(spec: ProviderSpec, prompt: str) -> str:
    return (await _run_openai_compatible_invocation(spec, prompt)).content


async def _run_mistral_invocation(prompt: str) -> ProviderInvocation:
    from agent.main import agent

    result = await agent.run(prompt)
    if result.text is None or not result.text.strip():
        raise RuntimeError("Coach returned no content")
    return ProviderInvocation(content=result.text.strip())


async def _run_mistral(prompt: str) -> str:
    return (await _run_mistral_invocation(prompt)).content


async def _invoke(spec: ProviderSpec, prompt: str) -> ProviderInvocation:
    if spec.kind == "mistral":
        return await _run_mistral_invocation(prompt)
    return await _run_openai_compatible_invocation(spec, prompt)


def _is_local_provider(spec: ProviderSpec) -> bool:
    if spec.base_url is None:
        return False
    return urlparse(spec.base_url).hostname in {"localhost", "127.0.0.1", "::1"}


def _result_from_invocation(spec: ProviderSpec, invocation: ProviderInvocation, started: float) -> CoachResult:
    measured_latency = (time.perf_counter() - started) * 1000
    latency = invocation.response_latency_ms if invocation.response_latency_ms is not None else measured_latency
    if invocation.response_cost_usd is not None:
        return CoachResult(
            content=invocation.content,
            provider=spec.name,
            latency_ms=round(latency, 1),
            cost_amount=invocation.response_cost_usd,
            cost_currency="USD",
            cost_note="coût OmniRoute communiqué",
            upstream_provider=invocation.upstream_provider,
        )
    if _is_local_provider(spec):
        return CoachResult(
            content=invocation.content,
            provider=spec.name,
            latency_ms=round(latency, 1),
            cost_amount=0.0,
            cost_currency="EUR",
            cost_note="inférence locale, hors matériel",
            upstream_provider=invocation.upstream_provider,
        )
    if (
        spec.input_cost_per_million is not None
        and spec.output_cost_per_million is not None
        and invocation.prompt_tokens is not None
        and invocation.completion_tokens is not None
    ):
        amount = (
            invocation.prompt_tokens * spec.input_cost_per_million
            + invocation.completion_tokens * spec.output_cost_per_million
        ) / 1_000_000
        return CoachResult(
            content=invocation.content,
            provider=spec.name,
            latency_ms=round(latency, 1),
            cost_amount=amount,
            cost_currency=spec.cost_currency,
            cost_note="estimation selon tarif configuré",
            upstream_provider=invocation.upstream_provider,
        )
    return CoachResult(
        content=invocation.content,
        provider=spec.name,
        latency_ms=round(latency, 1),
        cost_note="tarif non communiqué",
        upstream_provider=invocation.upstream_provider,
    )


async def run_llm(prompt: str) -> CoachResult:
    try:
        providers = await configured_runtime_providers()
    except LLMConfigurationError as error:
        raise NoLLMAvailable("No usable LLM provider is configured") from error
    if not providers:
        raise NoLLMAvailable("No LLM provider is configured")
    for spec in providers:
        started = time.perf_counter()
        try:
            invocation = await _invoke(spec, prompt)
            return _result_from_invocation(spec, invocation, started)
        except Exception as error:
            logger.warning("LLM provider %s failed (%s)", spec.name, type(error).__name__)
    raise NoLLMAvailable("All configured LLM providers failed")


async def test_provider(spec: ProviderSpec, prompt: str = "Réponds uniquement avec OK") -> CoachResult:
    started = time.perf_counter()
    invocation = await _invoke(spec, prompt)
    return _result_from_invocation(spec, invocation, started)


async def run_llm_with_fallback(
    prompt: str, fallback: Callable[[], str] | None = None
) -> CoachResult:
    started = time.perf_counter()
    try:
        return await run_llm(prompt)
    except Exception:
        if fallback is None or not callable(fallback):
            raise
        content = fallback()
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("Fallback returned no content")
        return CoachResult(
            content=content.strip(),
            provider="local_rules",
            fallback=True,
            latency_ms=round((time.perf_counter() - started) * 1000, 1),
            cost_amount=None,
            cost_currency=None,
            cost_note="secours local ; coût d’un éventuel appel externe non estimé",
        )
