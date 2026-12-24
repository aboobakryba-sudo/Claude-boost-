"""Who may call the API host from a browser.

Shipped by `fastapi`, not `core`: these settings describe the HTTP host, and nothing outside
`apps/api` reads them.
"""

from env._base import BaseEnv


class Env(BaseEnv):
    cors_origin: str = "http://localhost:3001"

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origin.split(",") if origin.strip()]


env = Env()
