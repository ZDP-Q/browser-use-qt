from __future__ import annotations

import json
from pathlib import Path

from .models import AppConfig, app_config_from_raw


CONFIG_PATH = Path("app_config.json")


def load_config() -> AppConfig:
    if not CONFIG_PATH.exists():
        return AppConfig.default()
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return AppConfig.default()
        return app_config_from_raw(raw)
    except Exception:
        return AppConfig.default()


def save_config(config: AppConfig) -> None:
    config.ensure_valid()
    CONFIG_PATH.write_text(
        json.dumps(config.to_json(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
