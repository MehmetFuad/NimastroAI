"""İlk açılış sihirbazı — dil, ses, API anahtarı, izinler."""
from __future__ import annotations

from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                             QLabel, QLineEdit, QVBoxLayout)

import settings_store


class OnboardingDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nimastro'ya Hoş Geldiniz")
        self.setMinimumWidth(460)
        self.setStyleSheet(
            "QDialog{background:#11161d;color:#f4ede4;font-family:'Segoe UI';}"
            "QLabel{color:#d8cec3;} QCheckBox{color:#e8dfd6;}"
            "QLineEdit,QComboBox{background:#1a2029;border:1px solid #33404d;"
            "border-radius:8px;padding:6px;color:#fff8f0;}"
            "QPushButton{background:#1c232c;border:1px solid #3a4755;"
            "border-radius:8px;padding:6px 12px;color:#f4ede4;}"
            "QPushButton:hover{background:#26303b;}"
        )
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Nimastro ekranını görür, takıldığın yerde sıradaki adımı gösterir.\n"
            "Ekran değişince kendisi ilerler; tıklama yapmaz."))
        layout.addWidget(QLabel("Dil:"))
        self.lang = QComboBox()
        self.lang.addItem("Türkçe", "tr")
        self.lang.addItem("English", "en")
        layout.addWidget(self.lang)
        layout.addWidget(QLabel("Türkçe ses:"))
        self.voice = QComboBox()
        self.voice.addItem("Kadın · EmelNeural (önerilen)", "tr-TR-EmelNeural")
        self.voice.addItem("Erkek · AhmetNeural", "tr-TR-AhmetNeural")
        layout.addWidget(self.voice)
        layout.addWidget(QLabel("Gemini API anahtarı (.env dosyasına yazılır):"))
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.Password)
        self.api_key.setPlaceholderText("AIza... veya AQ...")
        layout.addWidget(self.api_key)
        self.allow_screen = QCheckBox("Ekran görüntüsüne erişim izni")
        self.allow_screen.setChecked(True)
        layout.addWidget(self.allow_screen)
        self.allow_mic = QCheckBox("Mikrofon izni (sesli komut)")
        self.allow_mic.setChecked(True)
        layout.addWidget(self.allow_mic)
        self.error_watcher = QCheckBox("Hata gözcüsünü aç")
        self.error_watcher.setChecked(False)
        layout.addWidget(self.error_watcher)
        self.stuck_mode = QCheckBox("Takıldım modunu aç (20 sn ipucu)")
        self.stuck_mode.setChecked(False)
        layout.addWidget(self.stuck_mode)
        self.telemetry = QCheckBox("Anonim yerel telemetri (ağa gönderilmez)")
        self.telemetry.setChecked(False)
        layout.addWidget(self.telemetry)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Başla")
        buttons.button(QDialogButtonBox.Cancel).setText("Sonra")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def save(self) -> None:
        values = {
            "language": self.lang.currentData(),
            "onboarding_done": True,
            "allow_screen": self.allow_screen.isChecked(),
            "allow_mic": self.allow_mic.isChecked(),
            "error_watcher": self.error_watcher.isChecked(),
            "stuck_mode": self.stuck_mode.isChecked(),
            "telemetry": self.telemetry.isChecked(),
        }
        settings_store.save(values)
        env: dict[str, str] = {
            "NIMASTRO_LANG": str(self.lang.currentData()),
            "NIMASTRO_VOICE_TR": str(self.voice.currentData()),
        }
        key = self.api_key.text().strip()
        if key:
            env["GEMINI_API_KEY_1"] = key
        try:
            settings_store.write_env(env)
        except OSError:
            pass
