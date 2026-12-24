import json
from collections.abc import MutableMapping
from typing import Any

import httpx
import pytest
from api import auth
from api.auth import AuthenticationError, get_current_user, resolve_user_id
from fastapi import HTTPException, WebSocket, WebSocketException
from starlette.requests import Request
from utils.mistral import CallerCredentials


def _request(headers: dict[str, str] | None = None) -> Request:
    return Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "root_path": "",
            "headers": [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()],
            "client": ("test", 123),
            "server": ("test", 80),
        }
    )


def _websocket(origin: str | None = None) -> WebSocket:
    headers = [] if origin is None else [(b"origin", origin.encode())]

    async def receive() -> dict[str, str]:
        return {"type": "websocket.connect"}

    async def send(message: MutableMapping[str, Any]) -> None:
        return None

    return WebSocket(
        {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "scheme": "ws",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "root_path": "",
            "headers": headers,
            "client": ("test", 123),
            "server": ("test", 80),
            "subprotocols": [],
        },
        receive,
        send,
    )


@pytest.mark.asyncio
async def test_identity_is_resolved_with_the_caller_token(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, str] = {}

    class Client:
        def __init__(self, **options: object) -> None:
            seen["options"] = json.dumps(options, sort_keys=True)

        async def __aenter__(self) -> "Client":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def get(self, url: str, headers: dict[str, str]) -> httpx.Response:
            seen["url"] = url
            seen["authorization"] = headers["Authorization"]
            return httpx.Response(200, json={"id": "user-a"}, request=httpx.Request("GET", url))

    monkeypatch.setattr(auth.httpx, "AsyncClient", Client)
    user_id = await resolve_user_id(CallerCredentials(server_url="https://gateway.test/v1/proxy/", token="test-token"))

    assert user_id == "user-a"
    assert seen["url"] == "https://gateway.test/v1/proxy/v1/users/me"
    assert seen["authorization"] == "Bearer test-token"
    assert "follow_redirects" in seen["options"]


@pytest.mark.asyncio
async def test_http_requires_a_caller(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth, "caller_credentials", lambda: None)

    with pytest.raises(HTTPException) as error:
        await get_current_user(_request())

    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_websocket_rejects_an_untrusted_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth.http_env, "cors_origin", "https://web.example.com")
    monkeypatch.setattr(auth, "caller_credentials", lambda: None)

    with pytest.raises(WebSocketException) as error:
        await get_current_user(_websocket("https://attacker.example.com"))

    assert error.value.code == 4403


@pytest.mark.asyncio
async def test_websocket_requires_a_caller(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth, "caller_credentials", lambda: None)

    with pytest.raises(WebSocketException) as error:
        await get_current_user(_websocket())

    assert error.value.code == 4401


@pytest.mark.asyncio
async def test_identity_failure_is_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    class Client:
        def __init__(self, **options: object) -> None:
            return None

        async def __aenter__(self) -> "Client":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def get(self, url: str, headers: dict[str, str]) -> httpx.Response:
            return httpx.Response(503, request=httpx.Request("GET", url))

    monkeypatch.setattr(auth.httpx, "AsyncClient", Client)

    with pytest.raises(AuthenticationError) as error:
        await resolve_user_id(CallerCredentials(server_url="https://gateway.test", token="test-token"))

    assert error.value.status_code == 401
