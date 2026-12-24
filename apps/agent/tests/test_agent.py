"""The agent assembles and loads in this app, whatever capabilities are installed.

`assemble` fails loudly on a contribution that does not register (the agents toolkit's own tests pin
that), so loading the agent the way the SDK's CLI does is the check that the installed set assembles.
"""

import pytest
from mistralai_capabilities.agents.assembly import assemble
from mistralai_capabilities.agents.hook_chain import handles_post_agent_turn


@pytest.mark.parametrize(
    ("deployment", "expected"),
    [
        ("shop-agent", "agent-shop"),
        ("-agent", "app-agent"),
        ("my.app-agent", "app-agent"),
        (f"{'a' * 60}-agent", "app-agent"),
        ("deployment-shop-me", "app-agent"),
        ("", "app-agent"),
    ],
)
def test_a_deployed_agent_is_named_after_its_deployment(
    monkeypatch: pytest.MonkeyPatch, deployment: str, expected: str
) -> None:
    # `mistral dev` relies on AGENT_NAME from the app's `.env`, which wins; this pins the default.
    from env.agents import Env

    monkeypatch.delenv("AGENT_NAME", raising=False)
    monkeypatch.setenv("DEPLOYMENT_NAME", deployment)
    assert Env(_env_file=None).agent_name == expected


def test_an_explicit_agent_name_wins_over_the_deployment(monkeypatch: pytest.MonkeyPatch) -> None:
    from env.agents import Env

    monkeypatch.setenv("AGENT_NAME", "agent-custom")
    monkeypatch.setenv("DEPLOYMENT_NAME", "shop-agent")
    assert Env(_env_file=None).agent_name == "agent-custom"


def test_post_agent_turn_has_one_route() -> None:
    # Several handlers would fold "last accept wins" on the original answer; assembly chains them.
    import agent

    assert sum(handles_post_agent_turn(hook) for hook in assemble(agent)["hooks"]) <= 1


def test_tavily_is_optional_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TAVILY_CREDENTIALS_NAME", raising=False)
    from env.agents import Env

    assert Env(_env_file=None).tavily_credentials_name is None


def test_tavily_credentials_name_can_be_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TAVILY_CREDENTIALS_NAME", "tavily-shared")
    from env.agents import Env

    assert Env(_env_file=None).tavily_credentials_name == "tavily-shared"
