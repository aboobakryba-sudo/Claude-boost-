import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


def test_every_module_selects_the_production_stage() -> None:
    config = json.loads((ROOT / "mistral.json").read_text(encoding="utf-8"))
    modules = {module["name"]: module for module in config["modules"] if module["type"] == "app"}

    assert set(modules) == {"agent", "api", "web"}
    for name, module in modules.items():
        assert module["build"]["target"] == "production", name
        dockerfile = ROOT / module["build"]["dockerfile"]
        stages = re.findall(r"^FROM\s+\S+\s+AS\s+(\S+)", dockerfile.read_text(encoding="utf-8"), re.MULTILINE)
        assert stages[-1] == "production", name
        assert "production" in stages, name
