"""Nimastro kullanıcı ayarları (JSON)."""
from __future__ import annotations

import json
from pathlib import Path

from config import BASE_DIR

SETTINGS_FILE = BASE_DIR / "settings.json"

DEFAULTS = {
    "onboarding_done": False,
    "error_watcher": False,
    "stuck_mode": False,
    "high_contrast": False,
    "large_text": False,
    "hide_guide_text": False,
    "telemetry": False,
    "auto_update_check": True,
    "language": "tr",
    "allow_screen": True,
    "allow_mic": True,
}


def load() -> dict:
    data = dict(DEFAULTS)
    try:
        if SETTINGS_FILE.is_file():
            saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                for key, value in saved.items():
                    if key in data:
                        data[key] = value
    except (OSError, ValueError):
        pass
    return data


def save(values: dict) -> None:
    data = load()
    for key, value in (values or {}).items():
        if key in data:
            data[key] = value
    try:
        SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                 encoding="utf-8")
    except OSError:
        pass


def write_env(values: dict[str, str]) -> None:
    """Basit .env güncelleme (onboarding için)."""
    path = BASE_DIR / ".env"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    lines = text.splitlines()
    for key, value in values.items():
        if value is None:
            continue
        replaced = False
        for index, line in enumerate(lines):
            if line.strip().startswith(key + "="):
                lines[index] = f"{key}={value}"
                replaced = True
                break
        if not replaced:
            lines.append(f"{key}={value}")
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
