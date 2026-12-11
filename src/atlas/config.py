from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class ToolConfig:
    workspace: Path
    mode: str = "sandbox"


def load_config(path="config.yaml"):
    config_path = Path(path)
    data = yaml.safe_load(config_path.read_text()) if config_path.exists() else {}
    data = data or {}
    if not isinstance(data, dict) or not isinstance(data.get("terminal", {}), dict):
        raise ValueError("Expected a mapping under terminal in config.yaml.")
    terminal = data.get("terminal", {})
    mode = terminal.get("mode", "sandbox")
    if mode not in ("sandbox", "full"):
        raise ValueError("Terminal mode must be sandbox or full.")
    workspace = Path(terminal.get("workspace", "~/.local/share/atlas/workspace")).expanduser()
    if not workspace.is_absolute():
        workspace = config_path.resolve().parent / workspace
    return ToolConfig(workspace.resolve(), mode)
