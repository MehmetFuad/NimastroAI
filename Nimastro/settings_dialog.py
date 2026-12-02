"""Nimastro ayarlar penceresi — erişilebilirlik, gözcüler, telemetri."""
from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                             QFrame, QHBoxLayout, QLabel, QPushButton,
                             QScrollArea, QVBoxLayout, QWidget)

import marketplace_dialog
import settings_store
from config import settings
from version import __version__


STYLE = """
QDialog { background:#0e1218; color:#f4ede4; font-family:'Segoe UI'; }
QLabel { color:#d9cfc4; }
QLabel#title { color:#fff7ee; font-size:19px; font-weight:700; letter-spacing:0.5px; }
QLabel#subtitle { color:#9f9184; font-size:10px; }
QLabel#section { color:#ffb176; font-size:10px; font-weight:700; letter-spacing:1px; }
QLabel#hint { color:#8f847a; font-size:10px; }
QFrame#card { background:#161c24; border:1px solid #28323e; border-radius:13px; }
QFrame#header { background:transparent; }
QCheckBox { color:#e8dfd6; spacing:9px; }
QCheckBox::indicator { width:16px; height:16px; border-radius:5px;
    border:1px solid #4a5867; background:#11161d; }
QCheckBox::indicator:hover { border-color:#ffb176; }
QCheckBox::indicator:checked { background:#ffb176; border-color:#ffb176; }
QComboBox { background:#11161d; border:1px solid #33404d; border-radius:8px;
    padding:6px 9px; color:#fff8f0; }
QComboBox QAbstractItemView { background:#151b23; color:#f4ede4;
    border:1px solid #33404d; selection-background-color:#2b3642; }
QPushButton { background:#1c232c; border:1px solid #3a4755; border-radius:8px;
    padding:6px 12px; color:#f4ede4; }
QPushButton:hover { background:#26303b; border-color:#536375; }
QPushButton#skill { background:rgba(255,177,118,0.10); border-color:#6c4d3b;
    color:#ffc493; text-align:left; padding:8px 12px; }
QPushButton#skill:hover { background:rgba(255,177,118,0.17); }
QScrollArea { border:none; background:transparent; }
QScrollArea > QWidget > QWidget { background:transparent; }
QDialogButtonBox QPushButton { min-width:86px; }
"""


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nimastro Ayarları")
        self.setMinimumSize(500, 600)
        self.resize(520, 710)
        self.setStyleSheet(STYLE)
        prefs = settings_store.load()

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 16)
        root.setSpacing(12)

        header = QFrame()
        header.setObjectName("header")
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(2, 0, 2, 0)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Nimastro Ayarları")
        title.setObjectName("title")
        subtitle = QLabel(f"v{__version__}  ·  {settings.model}  ·  canlı ekran koçu")
        subtitle.setObjectName("subtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header_row.addLayout(title_col, 1)
        live = QLabel("● CANLI")
        live.setStyleSheet("color:#ffb176;font-size:9px;font-weight:700;"
                           "letter-spacing:1px;padding-top:4px;")
        header_row.addWidget(live, 0, Qt.AlignTop)
        root.addWidget(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 4, 4)
        body.setSpacing(10)

        lang_card, lang_layout = self._card("DİL / LANGUAGE")
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("Türkçe", "tr")
        self.lang_combo.addItem("English", "en")
        index = self.lang_combo.findData(prefs.get("language", "tr"))
        if index >= 0:
            self.lang_combo.setCurrentIndex(index)
        lang_layout.addWidget(self.lang_combo)
        body.addWidget(lang_card)

        display_card, display_layout = self._card("GÖRÜNÜM")
        self.high_contrast = QCheckBox("Yüksek kontrast")
        self.high_contrast.setChecked(bool(prefs.get("high_contrast")))
        self.large_text = QCheckBox("Büyük yazı")
        self.large_text.setChecked(bool(prefs.get("large_text")))
        self.hide_text = QCheckBox("Ekranda yazı gösterme (sadece sesli anlat)")
        self.hide_text.setChecked(bool(prefs.get("hide_guide_text")))
        hint = QLabel("Yazı gizlenir; hedef işareti ve sesli anlatım devam eder.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        display_layout.addWidget(self.high_contrast)
        display_layout.addWidget(self.large_text)
        display_layout.addWidget(self.hide_text)
        display_layout.addWidget(hint)
        body.addWidget(display_card)

        follow_card, follow_layout = self._card("TAKİP")
        self.error_watcher = QCheckBox("Hata gözcüsü (hata penceresinde yardım öner)")
        self.error_watcher.setChecked(bool(prefs.get("error_watcher")))
        self.stuck_mode = QCheckBox("Takıldım modu (20 sn aynı ekranda ipucu öner)")
        self.stuck_mode.setChecked(bool(prefs.get("stuck_mode")))
        follow_hint = QLabel("Canlı takip varsayılan açıktır; ekran değişince sıradaki "
                             "adımı getirir. Gerekirse panelden Canlı'yı kapat.")
        follow_hint.setObjectName("hint")
        follow_hint.setWordWrap(True)
        follow_layout.addWidget(self.error_watcher)
        follow_layout.addWidget(self.stuck_mode)
        follow_layout.addWidget(follow_hint)
        body.addWidget(follow_card)

        privacy_card, privacy_layout = self._card("GİZLİLİK")
        self.telemetry = QCheckBox("Anonim yerel telemetri (ağa gönderilmez)")
        self.telemetry.setChecked(bool(prefs.get("telemetry")))
        self.auto_update = QCheckBox("Açılışta güncelleme kontrolü")
        self.auto_update.setChecked(bool(prefs.get("auto_update_check", True)))
        privacy_layout.addWidget(self.telemetry)
        privacy_layout.addWidget(self.auto_update)
        body.addWidget(privacy_card)

        skills_card, skills_layout = self._card("BECERİLER")
        market_btn = QPushButton("Skill Mağazası  ·  yerleşik koç paketleri")
        market_btn.setObjectName("skill")
        market_btn.clicked.connect(
            lambda: marketplace_dialog.MarketplaceDialog(self).exec_())
        skills_layout.addWidget(market_btn)
        body.addWidget(skills_card)

        shortcuts = QLabel("Klavye: Alt+1 Göster · Alt+2 Dinle · Alt+3 Canlı · "
                           "Alt+L dil · Alt+V ses · Alt+S ayarlar · Esc kapat")
        shortcuts.setObjectName("hint")
        shortcuts.setWordWrap(True)
        body.addWidget(shortcuts)
        body.addStretch(1)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Kaydet")
        buttons.button(QDialogButtonBox.Cancel).setText("Vazgeç")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _card(self, title: str):
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 13)
        layout.setSpacing(8)
        label = QLabel(title)
        label.setObjectName("section")
        layout.addWidget(label)
        return card, layout

    def values(self) -> dict:
        return {
            "language": self.lang_combo.currentData(),
            "error_watcher": self.error_watcher.isChecked(),
            "stuck_mode": self.stuck_mode.isChecked(),
            "high_contrast": self.high_contrast.isChecked(),
            "large_text": self.large_text.isChecked(),
            "hide_guide_text": self.hide_text.isChecked(),
            "telemetry": self.telemetry.isChecked(),
            "auto_update_check": self.auto_update.isChecked(),
        }
