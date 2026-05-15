"""Configuration loading and persistence for Retro Rocket Lander."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "game_config.json"


def load_config(path: Path | str = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Load the game configuration from JSON."""
    config_path = Path(path)
    with config_path.open("r", encoding="utf-8") as config_file:
        return json.load(config_file)


def save_config(config: dict[str, Any], path: Path | str = DEFAULT_CONFIG_PATH) -> None:
    """Persist the game configuration using stable formatting."""
    config_path = Path(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    with config_path.open("w", encoding="utf-8") as config_file:
        json.dump(config, config_file, indent=2)
        config_file.write("\n")
