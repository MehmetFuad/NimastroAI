"""Nimastro Skill SDK — manifest tabanli koç/otomasyon/dil/erişilebilirlik becerileri.

Her skill klasörü:
    manifest.json
    knowledge.md   (isteğe bağlı)
    handler.py     (isteğe bağlı, ileride tool'lar için)

Manifest alanları:
    id, name, type (coach|vision|automation|language|accessibility),
    version, triggers[], process_names[], app_names[],
    permissions[], knowledge, premium, signature
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from config import BASE_DIR

log = logging.getLogger("nimastro.skills")

SKILLS_DIR = BASE_DIR / "skills"
VALID_TYPES = {"coach", "vision", "automation", "language", "accessibility"}
TR_FOLD = str.maketrans({
    "ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
    "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c",
})


def _fold(text: str) -> str:
    return " ".join((text or "").translate(TR_FOLD).lower().split())


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class Skill:
    id: str
    name: str
    type: str
    version: str = "1.0.0"
    triggers: list[str] = field(default_factory=list)
    process_names: list[str] = field(default_factory=list)
    app_names: list[str] = field(default_factory=list)
    permissions: list[str] = field(default_factory=list)
    premium: bool = False
    trusted: bool = False
    path: Path | None = None
    _knowledge: str = ""

    def knowledge(self, max_chars: int = 4000) -> str:
        if not self._knowledge and self.path:
            file = self.path / "knowledge.md"
            try:
                if file.is_file():
                    self._knowledge = file.read_text(encoding="utf-8")
            except OSError:
                self._knowledge = ""
        return self._knowledge[:max_chars]

    def as_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "type": self.type,
                "version": self.version, "premium": self.premium,
                "trusted": self.trusted, "triggers": list(self.triggers),
                "app_names": list(self.app_names),
                "permissions": list(self.permissions)}


class SkillManager:
    def __init__(self, root: Path | None = None):
        self.root = Path(root or SKILLS_DIR)
        self.skills: list[Skill] = []
        self.errors: list[str] = []
        self.reload()

    def reload(self) -> None:
        self.skills = []
        self.errors = []
        if not self.root.is_dir():
            return
        for directory in sorted(self.root.iterdir()):
            if not directory.is_dir() or directory.name.startswith("_"):
                continue
            manifest_file = directory / "manifest.json"
            if not manifest_file.is_file():
                continue
            try:
                manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
                skill = self._build(manifest, directory)
                if skill:
                    self.skills.append(skill)
            except Exception as exc:  # noqa: BLE001
                log.warning("Skill yuklenemedi (%s): %s", directory.name, exc)
                self.errors.append(f"{directory.name}: {exc}")

    def _build(self, manifest: dict, directory: Path) -> Skill | None:
        skill_id = str(manifest.get("id") or directory.name).strip()
        skill_type = str(manifest.get("type") or "coach").strip().lower()
        if skill_type not in VALID_TYPES:
            raise ValueError(f"gecersiz type: {skill_type}")
        knowledge_file = directory / str(manifest.get("knowledge") or "knowledge.md")
        handler_file = directory / "handler.py"
        trusted = self._verify_signature(manifest, knowledge_file, handler_file)
        return Skill(
            id=skill_id,
            name=str(manifest.get("name") or skill_id),
            type=skill_type,
            version=str(manifest.get("version") or "1.0.0"),
            triggers=[_fold(item) for item in (manifest.get("triggers") or [])],
            process_names=[str(item).lower() for item in (manifest.get("process_names") or [])],
            app_names=[str(item) for item in (manifest.get("app_names") or [])],
            permissions=[str(item) for item in (manifest.get("permissions") or [])],
            premium=bool(manifest.get("premium", False)),
            trusted=trusted,
            path=directory,
        )

    def _verify_signature(self, manifest: dict, knowledge_file: Path,
                          handler_file: Path) -> bool:
        signature = manifest.get("signature")
        if not signature:
            return False
        public_key = (manifest.get("public_key") or "").strip()
        if not public_key:
            return False
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

            payload = "|".join([
                str(manifest.get("id", "")), str(manifest.get("version", "")),
                _sha256(knowledge_file.read_bytes()) if knowledge_file.is_file() else "",
                _sha256(handler_file.read_bytes()) if handler_file.is_file() else "",
            ]).encode("utf-8")
            key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key))
            key.verify(base64.b64decode(signature), payload)
            return True
        except Exception:  # noqa: BLE001
            return False

    def match(self, text: str, title: str = "", process_name: str = "") -> Skill | None:
        folded = _fold(text)
        title_fold = _fold(title)
        process = (process_name or "").lower()
        best: tuple[int, Skill] | None = None
        for skill in self.skills:
            score = 0
            if process and process in skill.process_names:
                score += 100
            if title_fold:
                for trigger in skill.triggers:
                    if trigger and trigger in title_fold:
                        score += 20
            for trigger in skill.triggers:
                if trigger and trigger in folded:
                    score += 5
            # Isim/uygulama adi metinde geciyorsa spesifik beceriyi one al.
            names = [skill.name, *skill.app_names]
            if any(_fold(name) and _fold(name) in folded for name in names):
                score += 15
            # Bonus yalnizca GERCEK eslesme varsa: eslesmeyen metin icin
            # rastgele bir koc becerisi secilip prompta girmesin.
            if score and skill.type in ("coach", "vision", "language"):
                score += 10
            if score and (best is None or score > best[0]):
                best = (score, skill)
        return best[1] if best else None

    def get(self, skill_id: str) -> Skill | None:
        return next((skill for skill in self.skills if skill.id == skill_id), None)

    def all(self) -> list[Skill]:
        return list(self.skills)


manager = SkillManager()
