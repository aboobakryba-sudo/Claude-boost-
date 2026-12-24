from pydantic import Field

from env._base import BaseEnv


class Env(BaseEnv):
    coach_llm_providers: str = ""
    coach_llm_timeout_seconds: float = Field(default=8.0, gt=0, le=60)
    coach_llm_max_tokens: int = Field(default=400, gt=0, le=4000)
    demo_mode: bool = False
    settings_admin_user_ids: str = ""
    transcription_provider: str = "voxtral"
    faster_whisper_model: str = "base"
    faster_whisper_device: str = "cpu"
    faster_whisper_compute_type: str = "int8"
    faster_whisper_model_dir: str = ""


env = Env()
