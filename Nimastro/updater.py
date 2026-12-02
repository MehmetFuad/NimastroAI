"""Basit güncelleme kontrolü (opt-in). NIMASTRO_UPDATE_URL bir JSON döndürmeli:
{"version": "1.2.0", "url": "https://.../Nimastro-Setup.exe", "notes": "..."}
URL .env veya ortam değişkeninden okunur.
"""
from __future__ import annotations

import logging

from config import env_value
from version import __version__

log = logging.getLogger("nimastro.updater")


def check() -> dict | None:
    url = (env_value("NIMASTRO_UPDATE_URL") or "").strip()
    if not url:
        return None
    try:
        import requests

        resp = requests.get(url, timeout=12)
        resp.raise_for_status()
        data = resp.json()
        latest = str(data.get("version") or "")
        if latest and latest != __version__:
            return {"version": latest, "url": str(data.get("url") or ""),
                    "notes": str(data.get("notes") or ""),
                    "current": __version__}
    except Exception as exc:  # noqa: BLE001
        log.debug("Guncelleme kontrolu basarisiz: %s", exc)
    return None
