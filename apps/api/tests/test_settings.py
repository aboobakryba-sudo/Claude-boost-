import pytest
from api._settings import SettingsPayload, require_settings_admin
from api.auth import UserPrincipal
from env.coaching import env as coaching_env
from fastapi import HTTPException
from pydantic import ValidationError


def test_settings_admin_is_an_exact_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(coaching_env, "settings_admin_user_ids", "user-a, user-b")
    require_settings_admin(UserPrincipal(id="user-a"))
    with pytest.raises(HTTPException) as error:
        require_settings_admin(UserPrincipal(id="user-a-other"))
    assert error.value.status_code == 403


def test_settings_reject_raw_api_keys() -> None:
    with pytest.raises(ValidationError):
        SettingsPayload.model_validate(
            {
                "llm_providers": [
                    {
                        "name": "omni",
                        "base_url": "https://llm.example/v1",
                        "model": "model",
                        "api_key": "secret",
                    }
                ]
            }
        )


def test_settings_accept_secret_environment_name() -> None:
    payload = SettingsPayload.model_validate(
        {
            "llm_providers": [
                {
                    "name": "omni",
                    "base_url": "https://llm.example/v1",
                    "model": "model",
                    "api_key_env": "OMNIROUTE_API_KEY",
                }
            ]
        }
    )
    assert payload.llm_providers[0].api_key_env == "OMNIROUTE_API_KEY"
