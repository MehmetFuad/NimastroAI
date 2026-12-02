"""Telemetri — varsayılan KAPALI, yalnızca yerel JSONL; ağa gönderim yok."""
from __future__ import annotations

import json
import time
from pathlib import Path

from config import BASE_DIR
import settings_store

TELEMETRY_FILE = BASE_DIR / "data" / "telemetry.jsonl"


def record(event: str, **fields) -> None:
    prefs = settings_store.load()
    if not prefs.get("telemetry"):
        return
    try:
        TELEMETRY_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = {"ts": time.time(), "event": event}
        payload.update({key: value for key, value in fields.items()
                        if isinstance(value, (str, int, float, bool))})
        with open(TELEMETRY_FILE, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
    except OSError:
        pass
