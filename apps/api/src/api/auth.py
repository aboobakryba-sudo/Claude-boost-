from dataclasses import dataclass
from typing import Annotated, NoReturn

import httpx
from env.api import env as http_env
from fastapi import Depends, HTTPException, WebSocket, WebSocketException
from starlette.requests import HTTPConnection
from utils.mistral import CallerCredentials, MistralNotConfiguredError, caller_credentials


@dataclass(frozen=True)
class UserPrincipal:
    id: str


class AuthenticationError(Exception):
    def __init__(self, status_code: int = 401, websocket_code: int = 4401) -> None:
        super().__init__("Authentication required")
        self.status_code = status_code
        self.websocket_code = websocket_code


class IdentityUnavailableError(AuthenticationError):
    def __init__(self) -> None:
        super().__init__(status_code=503, websocket_code=4503)


async def resolve_user_id(credentials: CallerCredentials) -> str:
    url = f"{credentials.server_url.rstrip('/')}/v1/users/me"
    try:
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=False) as client:
            response = await client.get(
                url,
                headers={"Authorization": f"Bearer {credentials.token}", "Accept": "application/json"},
            )
        if response.status_code != 200:
            raise AuthenticationError()
        payload = response.json()
    except AuthenticationError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as error:
        raise IdentityUnavailableError() from error
    user_id = payload.get("id") if isinstance(payload, dict) else None
    if not isinstance(user_id, str) or not user_id.strip():
        raise AuthenticationError()
    return user_id.strip()


def _websocket_origin_allowed(connection: WebSocket) -> bool:
    origin = connection.headers.get("origin")
    return origin is None or origin in set(http_env.cors_origins)


def _authentication_failure(connection: HTTPConnection, error: AuthenticationError) -> NoReturn:
    if isinstance(connection, WebSocket):
        raise WebSocketException(code=error.websocket_code, reason="Authentication required") from error
    raise HTTPException(status_code=error.status_code, detail="Authentication required") from error


async def get_current_user(connection: HTTPConnection) -> UserPrincipal:
    if isinstance(connection, WebSocket) and not _websocket_origin_allowed(connection):
        _authentication_failure(connection, AuthenticationError(status_code=403, websocket_code=4403))
    try:
        credentials = caller_credentials()
        if credentials is None:
            raise AuthenticationError()
        user_id = await resolve_user_id(credentials)
    except AuthenticationError as error:
        _authentication_failure(connection, error)
    except MistralNotConfiguredError:
        _authentication_failure(connection, AuthenticationError())
    return UserPrincipal(id=user_id)


CurrentUser = Annotated[UserPrincipal, Depends(get_current_user)]
