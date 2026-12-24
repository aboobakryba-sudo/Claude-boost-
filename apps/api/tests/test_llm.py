import json
from typing import Any
from uuid import uuid4

import httpx
import pytest
from api import _meetings, llm
from api.coaching import CoachingSuggestion
from api.llm import CoachResult, NoLLMAvailable, ProviderInvocation, ProviderSpec
from api.runtime_settings import RuntimeSettings, environment_settings
from db.models.transcript_segment import TranscriptSegment


@pytest.fixture(autouse=True)
def _environment_runtime_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    async def settings() -> RuntimeSettings:
        return environment_settings()

    monkeypatch.setattr(llm, "get_runtime_settings", settings)


def _segments() -> list[TranscriptSegment]:
    return [
        TranscriptSegment(
            meeting_id=uuid4(), speaker_id="a", text="Nous devons définir une action", start_s=0, end_s=1, position=1
        ),
        TranscriptSegment(
            meeting_id=uuid4(), speaker_id="b", text="Je note", start_s=1, end_s=2, position=2
        ),
        TranscriptSegment(
            meeting_id=uuid4(), speaker_id="c", text="D’accord", start_s=2, end_s=3, position=3
        ),
    ]


def test_provider_configuration_is_ordered_and_uses_secret_names(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        llm.coaching_env,
        "coach_llm_providers",
        json.dumps(
            [
                {
                    "name": "local",
                    "base_url": "http://127.0.0.1:11434/v1",
                    "model": "qwen2.5:7b",
                    "api_key_env": "LOCAL_LLM_KEY",
                },
                {"name": "omni", "kind": "openai_compatible", "base_url": "https://llm.example/v1", "model": "mistral/small"},
            ]
        ),
    )

    providers = llm.configured_providers()

    assert [provider.name for provider in providers] == ["local", "omni"]
    assert providers[0].api_key_env == "LOCAL_LLM_KEY"
    assert providers[1].base_url == "https://llm.example/v1"


def test_secrets_are_rejected_in_provider_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        llm.coaching_env,
        "coach_llm_providers",
        json.dumps([{"name": "bad", "base_url": "https://llm.example/v1", "model": "x", "api_key": "secret"}]),
    )

    with pytest.raises(llm.LLMConfigurationError, match="api_key_env"):
        llm.configured_providers()


@pytest.mark.asyncio
async def test_providers_are_tried_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        llm.coaching_env,
        "coach_llm_providers",
        json.dumps(
            [
                {"name": "first", "base_url": "https://first.example/v1", "model": "x"},
                {"name": "second", "base_url": "https://base.example/v1", "model": "y"},
            ]
        ),
    )

    async def fake_openai(spec: ProviderSpec, prompt: str) -> ProviderInvocation:
        assert prompt == "prompt"
        if spec.name == "first":
            raise RuntimeError("unavailable")
        return ProviderInvocation(content="réponse du second")

    monkeypatch.setattr(llm, "_run_openai_compatible_invocation", fake_openai)

    result = await llm.run_llm("prompt")

    assert result.provider == "second"
    assert result.content == "réponse du second"
    assert result.fallback is False


@pytest.mark.asyncio
async def test_fallback_is_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    async def unavailable() -> CoachResult:
        raise NoLLMAvailable("offline")

    monkeypatch.setattr(llm, "run_llm", unavailable)

    result = await llm.run_llm_with_fallback("prompt", lambda: "réponse locale")

    assert result.provider == "local_rules"
    assert result.fallback is True
    assert result.content == "réponse locale"


@pytest.mark.asyncio
async def test_live_coaching_uses_external_provider_before_heuristics(monkeypatch: pytest.MonkeyPatch) -> None:
    async def external(prompt: str) -> CoachResult:
        assert "Transcript récent" in prompt
        return CoachResult(content='{"kind":"response","text":"Suggestion externe"}', provider="omni")

    def unexpected_heuristic(*args: object, **kwargs: object) -> None:
        raise AssertionError("heuristics must not run before a provider failure")

    monkeypatch.setattr(_meetings, "run_llm", external)
    monkeypatch.setattr(_meetings, "generate_suggestion", unexpected_heuristic)

    suggestion = await _meetings.generate_live_suggestion(_segments(), "management")

    assert suggestion == CoachingSuggestion("response", "Suggestion externe", "omni", False)


@pytest.mark.asyncio
async def test_live_coaching_falls_back_only_after_provider_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    async def unavailable(prompt: str) -> CoachResult:
        raise NoLLMAvailable("offline")

    monkeypatch.setattr(_meetings, "run_llm", unavailable)

    suggestion = await _meetings.generate_live_suggestion(_segments(), "management")

    assert suggestion is not None
    assert suggestion.source == "local_rules"
    assert suggestion.fallback is True
    assert suggestion.kind == "action"


@pytest.mark.asyncio
async def test_external_no_suggestion_does_not_trigger_heuristics(monkeypatch: pytest.MonkeyPatch) -> None:
    async def external(prompt: str) -> CoachResult:
        return CoachResult(content='{"kind":"none","text":""}', provider="omni")

    monkeypatch.setattr(_meetings, "run_llm", external)

    assert await _meetings.generate_live_suggestion(_segments(), "management") is None


@pytest.mark.asyncio
async def test_missing_api_key_environment_does_not_make_a_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MISSING_LLM_KEY", raising=False)
    spec = ProviderSpec(
        name="local",
        base_url="https://llm.example/v1",
        model="x",
        api_key_env="MISSING_LLM_KEY",
    )

    with pytest.raises(llm.LLMConfigurationError, match="MISSING_LLM_KEY"):
        await llm._run_openai_compatible(spec, "prompt")


@pytest.mark.asyncio
async def test_qhse_live_coaching_requires_structured_assessment(monkeypatch: pytest.MonkeyPatch) -> None:
    async def external(prompt: str) -> CoachResult:
        assert '"assessment"' in prompt
        return CoachResult(
            content=(
                '{"kind":"response","text":"Vérifiez le risque",'
                '"assessment":{"facts":[],"requirements":[],"hypotheses":["Cause à confirmer"],'
                '"recommendations":["Faire valider"]}}'
            ),
            provider="omni",
        )

    monkeypatch.setattr(_meetings, "run_llm", external)

    suggestion = await _meetings.generate_live_suggestion(_segments(), "qhse")

    assert suggestion is not None
    assert suggestion.fallback is False
    assert suggestion.assessment is not None
    assert suggestion.assessment["hypotheses"] == ["Cause à confirmer"]


@pytest.mark.asyncio
async def test_qhse_live_coaching_uses_local_assessment_when_external_omits_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def external(prompt: str) -> CoachResult:
        return CoachResult(content='{"kind":"response","text":"Suggestion incomplete"}', provider="omni")

    monkeypatch.setattr(_meetings, "run_llm", external)

    suggestion = await _meetings.generate_live_suggestion(_segments(), "rail")

    assert suggestion is not None
    assert suggestion.fallback is True
    assert suggestion.assessment is not None
    assert set(suggestion.assessment) == {"facts", "requirements", "hypotheses", "recommendations"}


@pytest.mark.asyncio
async def test_openai_compatible_provider_uses_documented_request_shape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TEST_LLM_KEY", "test-key")
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": "réponse compatible"}}]},
        )

    real_client = httpx.AsyncClient

    def client_factory(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(llm.httpx, "AsyncClient", client_factory)
    spec = ProviderSpec(
        name="omni",
        base_url="https://llm.example/v1",
        model="mistral/test",
        api_key_env="TEST_LLM_KEY",
        max_tokens=123,
    )

    content = await llm._run_openai_compatible(spec, "prompt")

    assert content == "réponse compatible"
    assert len(requests) == 1
    request = requests[0]
    assert str(request.url) == "https://llm.example/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer test-key"
    payload = json.loads(request.content)
    assert payload["model"] == "mistral/test"
    assert payload["stream"] is False
    assert payload["max_tokens"] == 123


@pytest.mark.asyncio
async def test_omniroute_telemetry_uses_response_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "OK"}}], "usage": {"prompt_tokens": 2, "completion_tokens": 3}},
            headers={
                "X-OmniRoute-Response-Cost": "0.0000000000",
                "X-OmniRoute-Latency-Ms": "12.5",
                "X-OmniRoute-Provider": "local-upstream",
                "X-OmniRoute-Tokens-In": "2",
                "X-OmniRoute-Tokens-Out": "3",
            },
        )

    real_client = httpx.AsyncClient

    def client_factory(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(llm.httpx, "AsyncClient", client_factory)
    result = await llm.test_provider(
        ProviderSpec(name="omni", base_url="https://llm.example/v1", model="model")
    )

    assert result.cost_amount == 0.0
    assert result.cost_currency == "USD"
    assert result.latency_ms == 12.5
    assert result.upstream_provider == "local-upstream"
