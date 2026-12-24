"""Settings for the app's agent (`apps/agent`).

Its system prompt is ``agent/instructions.md`` followed by the ``agent/instructions/*.md`` fragments.
"""

import re

from pydantic import Field

from env._base import BaseEnv
from env.app import deployed_app_name

# The control plane's agent name rule (the Agents SDK's AGENT_NAME_PATTERN): lowercase letters, digits
# and hyphens, a letter or digit at both ends, at most 63 characters. A `.` marks a platform agent.
_AGENT_NAME = re.compile(r"^[a-z0-9](?:[-a-z0-9]*[a-z0-9])?$")
_AGENT_NAME_MAX_LENGTH = 63
_FALLBACK_AGENT_NAME = "app-agent"


def _default_agent_name() -> str:
    # A deployed app agent runs as the workflows deployment `<app>-agent`, which sets only
    # DEPLOYMENT_NAME: name it `agent-<app>` so each app in a workspace gets its own agent, unless
    # the SDK would refuse that name. The Dockerfile.agent CMD derives the worker, `<app>-worker`, from
    # the same name.
    app = deployed_app_name()
    if not app:
        return _FALLBACK_AGENT_NAME
    name = f"agent-{app}"
    if len(name) > _AGENT_NAME_MAX_LENGTH or _AGENT_NAME.fullmatch(name) is None:
        return _FALLBACK_AGENT_NAME
    return name


class Env(BaseEnv):
    # The name the agent is registered and served under: `mistral dev` serves it as this name, the
    # agent image's worker resolves its task queue from it, and the app's other modules reach the
    # agent by it. One name per deployment: the app's `.env` sets `AGENT_NAME` to `agent-<app>` (the
    # capability's envVars), so this default only applies when nothing sets it. A deployment named
    # `<app>-agent` defaults it to `agent-<app>`. The SDK refuses a name containing `.` (platform
    # agents), so the default does not take the local user name.
    agent_name: str = Field(default_factory=_default_agent_name)

    # The model the agent runs on. A setting so a workspace that is rate-limited on the default can
    # switch without editing the vendored `main.py`.
    agent_model: str = "mistral-large-4"

    tavily_credentials_name: str | None = None


env = Env()
