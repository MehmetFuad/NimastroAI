"""Skill mağazası görünümü (yerel katalog)."""
from __future__ import annotations

import os

from PyQt5.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QListWidget,
                             QListWidgetItem, QPushButton, QVBoxLayout)

from config import BASE_DIR
from skill_sdk import manager
from version import __version__


class MarketplaceDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Nimastro Skill Mağazası · v{__version__}")
        self.setMinimumSize(520, 420)
        self.setStyleSheet(
            "QDialog{background:#11161d;color:#f4ede4;}"
            "QLabel{color:#d8cec3;} QListWidget{background:#1a2029;"
            "border:1px solid #33404d;border-radius:8px;color:#f4ede4;}"
            "QPushButton{background:#1c232c;border:1px solid #3a4755;"
            "border-radius:8px;padding:6px 12px;color:#f4ede4;}"
            "QPushButton:hover{background:#26303b;}"
        )
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Yerleşik koç ve otomasyon becerileri. Premium paketler için "
            "`premium: true`; imzalı paketler Ed25519 ile doğrulanır."))
        self.list = QListWidget()
        layout.addWidget(self.list)
        self.refresh()
        row = QVBoxLayout()
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        open_folder = QPushButton("Skill klasörünü aç")
        open_folder.clicked.connect(lambda: os.startfile(str(BASE_DIR / "skills")))  # noqa: S606
        reload_btn = QPushButton("Yeniden yükle")
        reload_btn.clicked.connect(self.reload)
        layout.addWidget(open_folder)
        layout.addWidget(reload_btn)

    def refresh(self) -> None:
        self.list.clear()
        for skill in manager.all():
            badges = []
            if skill.premium:
                badges.append("PREMIUM")
            if skill.trusted:
                badges.append("İMZALI")
            label = f"{skill.name}  [{skill.type}]"
            if badges:
                label += "  · " + " · ".join(badges)
            item = QListWidgetItem(label)
            item.setToolTip(f"id: {skill.id} | sürüm: {skill.version}")
            self.list.addItem(item)

    def reload(self) -> None:
        manager.reload()
        self.refresh()
