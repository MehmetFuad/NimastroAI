"""Nimastro ayarlari — API anahtarlari ve ayarlar .env dosyasindan okunur."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

BASE_DIR = Path(__file__).resolve().parent


def _float(value: str, default: float) -> float:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


def _values() -> dict[str, str]:
    values: dict[str, str] = {}
    for path in (BASE_DIR / ".env",):
        if not path.is_file():
            continue
        try:
            for key, value in dotenv_values(path).items():
                if value is not None and str(value).strip() and key not in values:
                    values[key] = str(value).strip().strip('"').strip("'")
        except OSError:
            pass
    for key, value in os.environ.items():
        if value:
            values[key] = value
    return values


_V = _values()


def _get(name: str, default: str = "") -> str:
    return _V.get(name, default)


def env_value(name: str, default: str = "") -> str:
    """.env + ortam degiskeni birlesik gorunumu (moduller arasi genel erisim)."""
    return _V.get(name, default)


def _models() -> list[str]:
    primary = _get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    models: list[str] = []
    for part in _get("NIMASTRO_MODELS").replace(";", ",").split(","):
        part = part.strip()
        if part and part not in models:
            models.append(part)
    if primary and primary not in models:
        models.insert(0, primary)
    return models or ["gemini-3.5-flash-lite"]


def _keys() -> list[str]:
    keys: list[str] = []
    for index in range(1, 6):
        value = _get(f"GEMINI_API_KEY_{index}")
        if value and value not in keys:
            keys.append(value)
    for part in _get("GEMINI_API_KEYS").replace(";", ",").replace("\n", ",").split(","):
        part = part.strip().strip('"').strip("'")
        if part and part not in keys:
            keys.append(part)
    singleton = _get("GEMINI_API_KEY")
    if singleton and singleton not in keys:
        keys.append(singleton)
    return keys


@dataclass
class Settings:
    gemini_keys: list[str] = field(default_factory=_keys)
    model: str = field(default_factory=lambda: _get("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    models: list[str] = field(default_factory=_models)
    language: str = field(
        default_factory=lambda: (_get("NIMASTRO_LANG", "tr") or "tr").lower()[:2]
    )
    voice_tr: str = field(
        default_factory=lambda: _get("NIMASTRO_VOICE_TR", "tr-TR-EmelNeural")
    )
    voice_en: str = field(
        default_factory=lambda: _get("NIMASTRO_VOICE_EN", "en-GB-SoniaNeural")
    )
    tts_rate: str = field(default_factory=lambda: _get("NIMASTRO_TTS_RATE", "+18%"))
    tts_pitch: str = field(default_factory=lambda: _get("NIMASTRO_TTS_PITCH", "+3Hz"))
    key_interval: float = field(
        default_factory=lambda: _float(_get("GEMINI_KEY_INTERVAL"), 4.3)
    )
    max_wait: float = field(
        default_factory=lambda: _float(_get("GEMINI_MAX_WAIT"), 8.0)
    )

    def voice_for(self, language: str | None = None) -> str:
        return self.voice_en if (language or self.language) == "en" else self.voice_tr

    @property
    def has_keys(self) -> bool:
        return bool(self.gemini_keys)


settings = Settings()
