import json
import logging
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx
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


@dataclass(frozen=True)
class CoachResult:
    content: str
    provider: str
    fallback: bool = False


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise LLMConfigurationError(f"{field} must be a non-empty string")
    return value.strip()


def _provider_from_mapping(item: object) -> ProviderSpec:
    if not isinstance(item, dict):
        raise LLMConfigurationError("Each COACH_LLM_PROVIDERS entry must be an object")
    if "api_key" in item:
        raise LLMConfigurationError("Use api_key_env instead of putting a secret in COACH_LLM_PROVIDERS")
    name = _text(item.get("name", "provider"), "name")
    kind = _text(item.get("kind", "openai_compatible"), "kind")
    if kind in {"mistral", "agent"}:
        return ProviderSpec(name=name, kind="mistral")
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
    return [_provider_from_mapping(item) for item in value]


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


async def _run_openai_compatible(spec: ProviderSpec, prompt: str) -> str:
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
        content = _response_content(response.json())
    if not content:
        raise RuntimeError("LLM response has empty content")
    return content


async def _run_mistral(prompt: str) -> str:
    from agent.main import agent

    result = await agent.run(prompt)
    if result.text is None or not result.text.strip():
        raise RuntimeError("Coach returned no content")
    return result.text.strip()


async def run_llm(prompt: str) -> CoachResult:
    try:
        providers = configured_providers()
    except LLMConfigurationError as error:
        raise NoLLMAvailable("No usable LLM provider is configured") from error
    if not providers:
        raise NoLLMAvailable("No LLM provider is configured")
    for spec in providers:
        try:
            if spec.kind == "mistral":
                content = await _run_mistral(prompt)
            else:
                content = await _run_openai_compatible(spec, prompt)
            return CoachResult(content=content, provider=spec.name)
        except Exception as error:
            logger.warning("LLM provider %s failed (%s)", spec.name, type(error).__name__)
    raise NoLLMAvailable("All configured LLM providers failed")


async def run_llm_with_fallback(
    prompt: str, fallback: Callable[[], str] | None = None
) -> CoachResult:
    try:
        return await run_llm(prompt)
    except Exception:
        if fallback is None or not callable(fallback):
            raise
        content = fallback()
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("Fallback returned no content")
        return CoachResult(content=content.strip(), provider="local_rules", fallback=True)
