from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Load YAML configuration. Optional path defaults to ``config.yaml`` next to cwd."""
    cfg_path = Path(path) if path else Path("config.yaml")
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {cfg_path.resolve()}")
    with cfg_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError("Root configuration must be a mapping")
    return data


def resolve_project_path(base: Path, maybe_relative: str) -> Path:
    p = Path(maybe_relative)
    return p if p.is_absolute() else (base / p).resolve()
