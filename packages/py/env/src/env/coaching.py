from pydantic import Field

from env._base import BaseEnv


class Env(BaseEnv):
    coach_llm_providers: str = ""
    coach_llm_timeout_seconds: float = Field(default=8.0, gt=0, le=60)
    coach_llm_max_tokens: int = Field(default=400, gt=0, le=4000)


env = Env()
