"""The app's agent, as the Agents SDK's CLI finds it from the app root.

The agent image builds from the root (`deploy/docker/Dockerfile.agent`), so the deploy runs there:

    bash tools/uv.sh run --all-packages agents deploy . --dockerfile deploy/docker/Dockerfile.agent

The SDK loads `main:agent` from a project that declares no entrypoint, and the root `pyproject.toml`
declares none, so this module re-exports the agent defined in `apps/agent/src/agent/main.py`.
"""

from agent.main import agent

__all__ = ["agent"]
