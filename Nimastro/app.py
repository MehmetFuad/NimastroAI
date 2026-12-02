"""Nimastro — ekran kocu masaustu uygulamasi.

Ekrani Gemini multimodal ile okur; takildigin yerde adim adim anlatir,
hedefi yuvarlak/ok/cizgi ile isaretler. Mikrofonla TR/EN komut alir,
kadin ve akici bir sesle yanit verir. Tiklama YAPMAZ; yalnizca gosterir.
"""
from __future__ import annotations

import ctypes
import hashlib
import io
import logging
import logging.handlers
import math
import os
import re
import sys
import time

from PyQt5.QtCore import (QPoint, QPointF, QRect, QRectF, Qt, QThread, QTimer,
                          pyqtSignal)
from PyQt5.QtGui import (QBrush, QColor, QFont, QFontMetrics, QKeySequence,
                         QLinearGradient, QPainter, QPainterPath, QPen,
                         QPolygonF, QRadialGradient)
from PyQt5.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit,
                             QMessageBox, QPushButton, QShortcut, QVBoxLayout,
                             QWidget)

import automation
import gemini_client
import knowledge
import onboarding
import settings_dialog
import settings_store
import skill_sdk
import telemetry
import updater
import version
import speech
from config import BASE_DIR, settings

LOG_FILE = BASE_DIR / "nimastro.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    handlers=[logging.handlers.RotatingFileHandler(
        LOG_FILE, maxBytes=1_000_000, backupCount=2, encoding="utf-8")],
)
log = logging.getLogger("nimastro")

STRINGS = {
    "tr": {
        "title": "NİMASTRO",
        "subtitle": "CANLI EKRAN KOÇU",
        "goal": "Ne yapmak istiyorsun? Örn. Unity'de sahneyi kaydet",
        "show": "Göster",
        "listen": "Dinle",
        "stop": "Durdur",
        "watch": "Canlı",
        "watching": "Canlı",
        "mute": "Ses",
        "muted": "Sessiz",
        "ready": "Hedefi yaz; ekran değişince kendim ilerlerim",
        "thinking": "Ekran inceleniyor…",
        "listening": "Dinliyorum… konuş, bitince otomatik duracak",
        "transcribing": "Ses yazıya çevriliyor…",
        "checking": "Ekran kontrol ediliyor…",
        "speaking": "Nimastro konuşuyor…",
        "following": "Ekran değişti; sıradaki adımı buluyorum…",
        "follow_limit": "Canlı takibi burada bırakıyorum; devam için Göster",
        "done": "Hedefe ulaştık efendim.",
        "stuck_repeat": "Aynı adımda takıldım; hedefe ulaştıysan çarpıdan kapatabilirsin.",
        "live_on": "Canlı takip açık",
        "live_off": "Canlı takip kapalı; Göster ile ilerlet",
        "no_keys": "Gemini anahtarı yok: .env dosyasına GEMINI_API_KEY_1 ekleyin",
        "error": "Hata",
        "step": "Adım",
        "target": "Hedef",
        "tip": "İpucu",
        "close": "Kapat",
        "mic_missing": "Mikrofon/sounddevice kullanılamıyor",
        "no_speech": "Ses algılanamadı, tekrar dene",
        "default_goal": "Ekranımda takıldım; sıradaki adımı göster ve hedefi işaretle.",
        "busy": "Şu an meşgulim; birazdan tekrar dene.",
        "note_saved": "Not kaydedildi: {title}",
        "note_empty": "Not içeriği boş.",
        "stuck_offer": "Takıldın mı? İstersen sana adım adım yardım edebilirim.",
        "error_offer": "Bir hata penceresi görünüyor efendim. Yardım ister misin?",
    },
    "en": {
        "title": "NIMASTRO",
        "subtitle": "LIVE SCREEN COACH",
        "goal": "What do you want to do? e.g. save a Unity scene",
        "show": "Show",
        "listen": "Listen",
        "stop": "Stop",
        "watch": "Live",
        "watching": "Live",
        "mute": "Voice",
        "muted": "Muted",
        "ready": "Set a goal; I move on when the screen changes",
        "thinking": "Analyzing the screen…",
        "listening": "Listening… speak; it stops automatically",
        "transcribing": "Transcribing…",
        "checking": "Checking the screen…",
        "speaking": "Nimastro is speaking…",
        "following": "Screen changed; finding the next step…",
        "follow_limit": "I will stop live follow here; press Show to continue",
        "done": "Looks like we reached the goal.",
        "stuck_repeat": "I am stuck on the same step; close it with the X if you are done.",
        "live_on": "Live follow is on",
        "live_off": "Live follow is off; use Show to advance",
        "no_keys": "No Gemini key: add GEMINI_API_KEY_1 to .env",
        "error": "Error",
        "step": "Step",
        "target": "Target",
        "tip": "Tip",
        "close": "Close",
        "mic_missing": "Microphone/sounddevice unavailable",
        "no_speech": "No speech detected, try again",
        "default_goal": "I'm stuck on my screen; show the next step and mark the target.",
        "busy": "I'm busy right now; try again in a moment.",
        "note_saved": "Note saved: {title}",
        "note_empty": "Note content is empty.",
        "stuck_offer": "Stuck? I can guide you step by step.",
        "error_offer": "An error window appeared. Do you want help?",
    },
}


def _enable_dpi() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:  # noqa: BLE001
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:  # noqa: BLE001
                pass


def _mix_color(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(int(a.red() + (b.red() - a.red()) * t),
                  int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t),
                  int(a.alpha() + (b.alpha() - a.alpha()) * t))


def draw_living_orb(p: QPainter, cx: float, cy: float, radius: float,
                    phase: float) -> None:
    """3B kurdele / sonsuzluk dugumu seklinde, yumusak isikli AI maskotu."""
    glow = QRadialGradient(cx, cy, radius * 1.55)
    glow.setColorAt(0.0, QColor(255, 190, 140, 88))
    glow.setColorAt(0.45, QColor(255, 154, 104, 34))
    glow.setColorAt(1.0, QColor(255, 154, 104, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(glow))
    p.drawEllipse(QRectF(cx - radius * 1.55, cy - radius * 1.55,
                         radius * 3.1, radius * 3.1))

    palette = [QColor(255, 177, 118), QColor(255, 235, 208),
               QColor(131, 220, 204), QColor(184, 158, 255)]
    count = 150
    rotation = phase * 0.32
    cos_r, sin_r = math.cos(rotation), math.sin(rotation)
    points: list[tuple[float, float, float, float]] = []
    for i in range(count + 1):
        t = i / count * math.pi * 2
        x = math.sin(t + phase * 0.26)
        y = 0.76 * math.sin(2 * t + phase * 0.36)
        z = 0.64 * math.cos(t + phase * 0.20)
        xr = x * cos_r + z * sin_r
        zr = -x * sin_r + z * cos_r
        persp = 1.0 + 0.20 * zr
        sx = cx + radius * 0.82 * xr * persp
        sy = cy + radius * 0.66 * y * persp - radius * 0.08 * zr
        points.append((sx, sy, zr, t))

    # Parcalar derinlige gore arkadan one siralanir; her parca tam opak cizilir
    # ki on yuz arkadaki ici gosterMESIN. Isik cizgisi de ayni derinlikte,
    # parcayi hemen ardindan cizilir (ustte kalmaz).
    segments: list[tuple[float, QPolygonF, QColor, tuple | None]] = []
    for i in range(count):
        x0, y0, z0, t0 = points[i]
        x1, y1, z1, t1 = points[i + 1]
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        depth0 = (z0 + 1.0) * 0.5
        depth1 = (z1 + 1.0) * 0.5
        width0 = radius * (0.050 + 0.085 * depth0)
        width1 = radius * (0.050 + 0.085 * depth1)
        poly = QPolygonF([
            QPointF(x0 + nx * width0, y0 + ny * width0),
            QPointF(x1 + nx * width1, y1 + ny * width1),
            QPointF(x1 - nx * width1, y1 - ny * width1),
            QPointF(x0 - nx * width0, y0 - ny * width0),
        ])
        # Duzgun renk gecisi: 4 adimli palet dongusu (son->ilk kesismez).
        hue_pos = (t0 / (math.pi * 2)) * 4.0
        base_idx = int(hue_pos) % 4
        base = _mix_color(palette[base_idx], palette[(base_idx + 1) % 4],
                          hue_pos - int(hue_pos))
        shade = 0.58 + 0.42 * depth0
        # Tam opak: derinlik golgesi renkten yapilir, alfa'dan degil.
        color = QColor(min(255, int(base.red() * shade + 18)),
                       min(255, int(base.green() * shade + 14)),
                       min(255, int(base.blue() * shade + 14)),
                       255)
        line = None
        if z0 >= 0.18 and z1 >= 0.18:
            line = (x0, y0, x1, y1, z0)
        segments.append(((z0 + z1) * 0.5, poly, color, line))

    segments.sort(key=lambda item: item[0])
    p.setPen(Qt.NoPen)
    for _, poly, color, line in segments:
        p.setBrush(color)
        p.drawPolygon(poly)
        if line is None:
            continue
        x0, y0, x1, y1, z0 = line
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 248, 235, 120 + int(80 * (z0 + 1) / 2)),
                      max(1.0, radius * 0.022), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(x0, y0), QPointF(x1, y1))



def _assert_topmost(widget: QWidget) -> None:
    """Windows'ta pencereyi görev çubuğu/Start menüsünün de üstünde tutar."""
    if os.name != "nt":
        return
    try:
        hwnd = int(widget.winId())
        flags = 0x0001 | 0x0002 | 0x0010 | 0x0040  # NOSIZE|NOMOVE|NOACTIVATE|SHOW
        ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, flags)
    except Exception:  # noqa: BLE001
        pass


def _exclude_from_capture(widget: QWidget) -> None:
    """Kendi penceremizi ekran goruntusunden cikar (destekliyorsa)."""
    if os.name != "nt":
        return
    try:
        ctypes.windll.user32.SetWindowDisplayAffinity(
            int(widget.winId()), 0x00000011)  # WDA_EXCLUDEFROMCAPTURE
    except Exception:  # noqa: BLE001
        pass


_TR_FOLD = str.maketrans({
    "ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
    "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c",
})
# Fiil gövdeleri + yaygın ekler: "açmak istiyorum", "başlatır mısın",
# "kaydetmek" gibi ifadeler de rehber (görev) olarak yorumlanır.
_TASK_STEMS = (
    "ac|goster|tikla|bul|ogret|kaydet|kapat|tara|kur|ekle|sil|degistir|"
    "baslat|calistir|kopyala|yapistir|tasi|olustur|indir|yukle|yap|guncelle|"
    "ayarla|coz"
)
_TASK_SUFFIX = "mak|mek|ar|er|ir|acak|ecek|iyor|ilir|ilabilir"
_ACTION_WORDS = (
    "click|save|open|launch|start|close|scan|enable|disable|install|turn off|"
    "add|remove|delete|extrude|show me"
)
# Gorev gvdeleri ve ekleri gruplanmali: yoksa "(?:ek)?" yalnizca son gvdye
# baglanir ve "kaydetmek"/"acmak" gibi kelimeler eslesmez.
_STEM_GROUP = f"(?:{_TASK_STEMS})"
_SUFFIX_GROUP = f"(?:{_TASK_SUFFIX})"
# Güçlü işaretleme: fiil/aksiyon varsa sohbet kelimesi olsa bile rehber açılır
# ("saat 10'da dosyayı açmak istiyorum" → rehber, sohbet değil).
_TASK_ACTION_RE = re.compile(
    rf"\b(?:{_STEM_GROUP}{_SUFFIX_GROUP}?|{_ACTION_WORDS})\b",
    re.IGNORECASE,
)
# Zayıf ipuçları: sohbet kelimesi yokken rehber sayılır.
_TASK_RE = re.compile(
    rf"\b(?:nasil|nerede|adim|yardim|kurulum|calistirma|gosterme|kaydetme|"
    rf"how (?:do|can|should|to)|where is|find|step|"
    rf"{_STEM_GROUP}{_SUFFIX_GROUP}?|{_ACTION_WORDS})\b",
    re.IGNORECASE,
)
_CHAT_RE = re.compile(
    r"\b(hava|weather|saat|time|gunlerden|tarih|date|haber|news|kim\w*|who|nedir|"
    r"ne demek|what is|matematik|joke|saka|nasilsin\w*|how are you|merhaba|hello|"
    r"tesekkur\w*|thanks\w*|sagol\w*|eyvallah|gorusuruz|borsa|stock|hisse)\b",
    re.IGNORECASE,
)
_COMPLETION_TERMS = (
    "oldu mu", "oldumu", "tamam mi", "tamamlandi mi", "tamamlandi",
    "basar", "basardi", "success", "did it work", "is it done", "does it work",
    "worked", "kontrol et", "check if", "verify",
)
_HISTORY_TERMS = (
    "en son", "son gorev", "onceki gorev", "ne yaptik", "ne oldu",
    "last task", "previous task", "what did we", "what was the task",
)


def _fold(text: str) -> str:
    return " ".join((text or "").translate(_TR_FOLD).lower().split())


def _is_completion(text: str) -> bool:
    folded = _fold(text)
    return any(term in folded for term in _COMPLETION_TERMS)


def _is_history(text: str) -> bool:
    folded = _fold(text)
    return any(term in folded for term in _HISTORY_TERMS)


def _is_task(text: str) -> bool:
    return bool(_TASK_RE.search(_fold(text)))


def _is_task_action(text: str) -> bool:
    """Güçlü işaretleme: metinde gerçek bir fiil/aksiyon geçiyor mu?"""
    return bool(_TASK_ACTION_RE.search(_fold(text)))


def _is_chat_topic(text: str) -> bool:
    return bool(_CHAT_RE.search(_fold(text)))


class OrbWidget(QWidget):
    """Canli, beyaz-ten-kahve tonlarinda Nimastro kafasi. Tiklanabilir."""

    clicked = pyqtSignal()

    def __init__(self, parent=None, size: int = 54):
        super().__init__(parent)
        self._phase = 0.0
        self._size = size
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Nimastro'yu göster")
        timer = QTimer(self)
        timer.timeout.connect(self._tick)
        timer.start(45)

    def _tick(self) -> None:
        self._phase += 0.12
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        draw_living_orb(p, cx, cy, min(cx, cy) - 6, self._phase)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class DismissPin(QWidget):
    """Metin balonunun üstündeki küçük, tıklanabilir çarpı."""

    clicked = pyqtSignal()

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setFixedSize(24, 24)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Kapat")
        self._hover = False
        self._high_contrast = False
        self._top_timer = QTimer(self)
        self._top_timer.timeout.connect(self._keep_top)
        self._top_timer.start(600)

    def set_high_contrast(self, enabled: bool) -> None:
        self._high_contrast = bool(enabled)
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        _exclude_from_capture(self)
        _assert_topmost(self)

    def _keep_top(self) -> None:
        if self.isVisible():
            _assert_topmost(self)
            self.raise_()

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self._high_contrast:
            p.setBrush(QColor(0, 0, 0, 250))
            p.setPen(QPen(QColor(255, 235, 59), 1.4))
        else:
            p.setBrush(QColor(18, 22, 28, 238) if not self._hover
                       else QColor(36, 28, 26, 250))
            p.setPen(QPen(QColor(255, 177, 118, 210), 1.0))
        p.drawEllipse(rect)
        p.setPen(QPen(QColor(255, 240, 228) if not self._hover
                      else QColor(255, 190, 140), 1.7,
                      Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(8, 8), QPointF(16, 16))
        p.drawLine(QPointF(16, 8), QPointF(8, 16))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class Overlay(QWidget):
    """Tam ekran, tiklamayi geciren isaret katmani."""

    dismissed = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowTransparentForInput
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.NoFocus)
        screen = QApplication.primaryScreen()
        self._screen_rect = screen.geometry() if screen else QRect(0, 0, 1920, 1080)
        self.setGeometry(self._screen_rect)
        self._title = ""
        self._summary = ""
        self._tip = ""
        self._steps: list[dict] = []
        self._lang = "tr"
        self._index = 0
        self._progress = 0.0
        self._phase = 0.0
        self._hide_text = False
        self._large_text = False
        self._high_contrast = False
        self._pin = DismissPin()
        self._pin.clicked.connect(self.dismissed.emit)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._top_timer = QTimer(self)
        self._top_timer.timeout.connect(self._keep_on_top)
        self._top_timer.start(600)

    def set_hide_text(self, enabled: bool) -> None:
        self._hide_text = bool(enabled)
        if self._hide_text:
            self._pin.hide()
        self.update()

    def set_accessibility(self, large_text: bool, high_contrast: bool) -> None:
        self._large_text = bool(large_text)
        self._high_contrast = bool(high_contrast)
        self._pin.set_high_contrast(self._high_contrast)
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        _exclude_from_capture(self)
        self._keep_on_top()

    def hideEvent(self, event) -> None:
        self._pin.hide()
        super().hideEvent(event)

    def closeEvent(self, event) -> None:
        self._pin.hide()
        self._pin.close()
        super().closeEvent(event)

    def _keep_on_top(self) -> None:
        if not self.isVisible():
            return
        _assert_topmost(self)
        self.raise_()
        if self._pin.isVisible():
            _assert_topmost(self._pin)
            self._pin.raise_()

    def set_language(self, language: str) -> None:
        self._lang = "en" if language == "en" else "tr"
        self.update()

    def set_monitor(self, monitor: dict | None) -> None:
        """Overlay'u verilen (veya birincil) monitöre yerleştirir."""
        if monitor:
            rect = QRect(int(monitor.get("left", 0)), int(monitor.get("top", 0)),
                         int(monitor.get("width", 1920)),
                         int(monitor.get("height", 1080)))
        else:
            screen = QApplication.primaryScreen()
            rect = screen.geometry() if screen else QRect(0, 0, 1920, 1080)
        if rect.isValid() and rect != self._screen_rect:
            self._screen_rect = rect
            self.setGeometry(rect)

    def set_result(self, result: dict) -> None:
        self._title = str(result.get("title") or "Nimastro")
        self._summary = str(result.get("summary") or "")
        self._tip = str(result.get("tip") or "")
        self._steps = list(result.get("steps") or [])[:1]
        self._index = 0
        self._progress = 0.0
        self._timer.start(33)
        self._keep_on_top()
        self.update()

    def clear(self) -> None:
        self._steps = []
        self._summary = ""
        self._tip = ""
        self._title = ""
        self._index = 0
        self._progress = 0.0
        self._timer.stop()
        self._pin.hide()
        self.update()

    def current_step(self) -> dict | None:
        if not self._steps:
            return None
        return self._steps[self._index]

    def step_count(self) -> int:
        return len(self._steps)

    def _tick(self) -> None:
        self._phase += 0.09
        if self._progress < 1.0:
            self._progress = min(1.0, self._progress + 0.035)
        self.update()

    def _draw_orb(self, p: QPainter, cx: float, cy: float, radius: float = 26) -> None:
        draw_living_orb(p, cx, cy, radius, self._phase)

    def _draw_bubble(self, p: QPainter, text: str, anchor: QRectF) -> QRectF | None:
        if not text or self._hide_text:
            return None
        font = QFont("Segoe UI", 15 if self._large_text else 11)
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        metrics = QFontMetrics(font)
        max_width = min(480 if self._large_text else 410,
                        max(250, self.width() - 44))
        rect = metrics.boundingRect(QRect(0, 0, max_width - 64, 1000),
                                    Qt.TextWordWrap, text)
        box = QRectF(0, 0, max_width, rect.height() + 28)
        x = max(18, min(self.width() - box.width() - 18,
                        anchor.center().x() - box.width() / 2))
        y = anchor.top() - box.height() - 18
        if y < 18:
            y = min(self.height() - box.height() - 18,
                    anchor.bottom() + 18)
        box.moveTo(x, y)
        if self._high_contrast:
            p.setPen(QPen(QColor(255, 235, 59), 2.0))
            p.setBrush(QColor(0, 0, 0, 252))
            p.drawRoundedRect(box, 14, 14)
            p.setPen(QColor(255, 255, 255))
        else:
            p.setPen(QPen(QColor(255, 255, 255, 34), 1.0))
            p.setBrush(QColor(17, 21, 27, 244))
            p.drawRoundedRect(box, 14, 14)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 177, 118, 230))
            p.drawRoundedRect(QRectF(box.left() + 11, box.top() + 13, 3,
                                     max(8, box.height() - 26)), 2, 2)
            p.setPen(QColor(249, 242, 234))
        p.drawText(box.adjusted(23, 12, -34, -12),
                   Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignVCenter, text)
        return box

    def _sync_pin(self, box: QRectF | None) -> None:
        if box is None or self._hide_text:
            self._pin.hide()
            return
        point = self.mapToGlobal(QPoint(int(box.right() - 30),
                                       int(box.top() + 7)))
        x, y = point.x(), point.y()
        if not self._pin.isVisible() or self._pin.x() != x or self._pin.y() != y:
            self._pin.setGeometry(x, y, 24, 24)
            self._pin.show()
            self._pin.raise_()
            _assert_topmost(self._pin)

    def _target_path(self, rect: QRectF, shape: str) -> tuple[QPainterPath, float]:
        pad = max(8.0, min(16.0, min(rect.width(), rect.height()) * 0.12))
        outer = rect.adjusted(-pad, -pad, pad, pad)
        path = QPainterPath()
        if shape == "circle":
            path.addEllipse(outer)
        elif shape == "pill":
            path.addRoundedRect(outer, outer.height() / 2, outer.height() / 2)
        else:
            radius = min(13.0, max(7.0, outer.height() * 0.24))
            path.addRoundedRect(outer, radius, radius)
        return path, pad

    def _mascot_position(self, rect: QRectF) -> tuple[QPointF, float]:
        radius = 34.0
        margin = radius + 20
        candidates = [
            QPointF(rect.left() - margin - 46, rect.center().y()),
            QPointF(rect.right() + margin + 46, rect.center().y()),
            QPointF(rect.center().x(), rect.top() - margin - 34),
            QPointF(rect.center().x(), rect.bottom() + margin + 34),
        ]
        for point in candidates:
            if (margin <= point.x() <= self.width() - margin
                    and margin <= point.y() <= self.height() - margin):
                return point, radius
        return QPointF(max(margin, min(self.width() - margin, rect.left() - margin - 46)),
                       max(margin, min(self.height() - margin, rect.center().y()))), radius

    def _tether_anchor(self, rect: QRectF, mascot: QPointF, pad: float) -> QPointF:
        if mascot.x() < rect.left():
            return QPointF(rect.left() - pad, max(rect.top(), min(rect.bottom(), mascot.y())))
        if mascot.x() > rect.right():
            return QPointF(rect.right() + pad, max(rect.top(), min(rect.bottom(), mascot.y())))
        if mascot.y() < rect.top():
            return QPointF(max(rect.left(), min(rect.right(), mascot.x())), rect.top() - pad)
        return QPointF(max(rect.left(), min(rect.right(), mascot.x())), rect.bottom() + pad)

    def _draw_tether(self, p: QPainter, mascot: QPointF, end: QPointF,
                     radius: float) -> None:
        dx, dy = end.x() - mascot.x(), end.y() - mascot.y()
        length = math.hypot(dx, dy) or 1.0
        ux, uy = dx / length, dy / length
        start = QPointF(mascot.x() + ux * radius * 0.78,
                        mascot.y() + uy * radius * 0.78)
        bend = 18.0 if dy >= 0 else -18.0
        c1 = QPointF(start.x() + dx * 0.34 - uy * bend,
                     start.y() + dy * 0.34 + ux * bend)
        c2 = QPointF(start.x() + dx * 0.72 - uy * bend * 0.35,
                     start.y() + dy * 0.72 + ux * bend * 0.35)
        path = QPainterPath(start)
        path.cubicTo(c1, c2, end)
        color = (QColor(255, 235, 59) if self._high_contrast
                 else QColor(255, 177, 118, 220))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 50),
                      8, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path)
        p.setPen(QPen(color, 2.4, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path)
        tangent = path.pointAtPercent(0.97)
        tx, ty = end.x() - tangent.x(), end.y() - tangent.y()
        tlen = math.hypot(tx, ty) or 1.0
        vx, vy = tx / tlen, ty / tlen
        base = QPointF(end.x() - vx * 11, end.y() - vy * 11)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawPolygon(QPolygonF([
            end,
            QPointF(base.x() - vy * 5.2, base.y() + vx * 5.2),
            QPointF(base.x() + vy * 5.2, base.y() - vx * 5.2),
        ]))

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        width, height = self.width(), self.height()
        step = self.current_step()
        if step is None:
            box = None
            if self._summary:
                box = self._draw_bubble(p, self._summary,
                                        QRectF(width / 2 - 1, 100, 2, 2))
            self._sync_pin(box)
            return
        bbox = step.get("bbox")
        instruction = str(step.get("instruction") or "")
        if step.get("target"):
            instruction += f"\n{step['target']}"
        if self._tip:
            instruction += f"\n{self._tip}"
        if not bbox:
            self._draw_orb(p, 100, height * 0.25, 32)
            box = self._draw_bubble(
                p, instruction, QRectF(width / 2 - 1, height * 0.22, 2, 2))
            self._sync_pin(box)
            return
        ymin, xmin, ymax, xmax = bbox
        rect = QRectF(xmin / 1000 * width, ymin / 1000 * height,
                      (xmax - xmin) / 1000 * width,
                      (ymax - ymin) / 1000 * height)
        shape = str(step.get("shape") or "rect")
        path, pad = self._target_path(rect, shape)
        pulse = 0.5 + 0.5 * math.sin(self._phase * 2.1)

        if self._high_contrast:
            fill = QColor(255, 235, 59, 32)
            outline = QColor(255, 235, 59)
            glow = QColor(255, 235, 59, 42)
        else:
            fill = QColor(255, 177, 118, 22)
            outline = QColor(255, 177, 118, 242)
            glow = QColor(255, 177, 118, int(30 + 28 * pulse))
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawPath(path)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(glow, 13 + 4 * pulse, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path)
        p.setPen(QPen(outline, 2.8, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path)

        mascot, radius = self._mascot_position(rect)
        anchor = self._tether_anchor(rect, mascot, pad)
        self._draw_tether(p, mascot, anchor, radius)
        self._draw_orb(p, mascot.x(), mascot.y(), radius)
        box = self._draw_bubble(p, instruction, rect)
        self._sync_pin(box)



class AnalyzeWorker(QThread):
    result = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, png: bytes, goal: str, language: str,
                 skill_context: str = "", hwnd: int = 0, context: str = "",
                 origin: tuple[int, int] = (0, 0)):
        super().__init__()
        self.png = png
        self.goal = goal
        self.language = language
        self.skill_context = skill_context
        self.hwnd = hwnd
        self.context = context
        self.origin = origin

    def run(self) -> None:
        try:
            result = gemini_client.analyze_screen(
                self.png, self.goal, self.language, self.skill_context,
                self.context)
            try:
                import targeting

                result["steps"] = targeting.refine_steps(
                    self.png, result.get("steps") or [], self.hwnd,
                    origin=self.origin)
            except Exception as exc:  # noqa: BLE001
                log.debug("Hedef hassaslastirma atlandi: %s", exc)
            self.result.emit(result)
        except Exception as exc:  # noqa: BLE001
            log.exception("Analiz hatasi: %s", exc)
            self.error.emit(gemini_client.friendly_error(exc, self.language))


class AskWorker(QThread):
    result = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, question: str, language: str, context: str):
        super().__init__()
        self.question = question
        self.language = language
        self.context = context

    def run(self) -> None:
        try:
            self.result.emit(gemini_client.ask_text(
                self.question, self.language, self.context))
        except Exception as exc:  # noqa: BLE001
            log.exception("Sohbet hatasi: %s", exc)
            self.error.emit(gemini_client.friendly_error(exc, self.language))


class VerifyWorker(QThread):
    result = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, png: bytes, goal: str, steps: list, language: str):
        super().__init__()
        self.png = png
        self.goal = goal
        self.steps = steps
        self.language = language

    def run(self) -> None:
        try:
            self.result.emit(gemini_client.verify_completion(
                self.png, self.goal, self.steps, self.language))
        except Exception as exc:  # noqa: BLE001
            log.exception("Dogrulama hatasi: %s", exc)
            self.error.emit(gemini_client.friendly_error(exc, self.language))


class TranscribeWorker(QThread):
    result = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, wav: bytes, language: str):
        super().__init__()
        self.wav = wav
        self.language = language

    def run(self) -> None:
        try:
            self.result.emit(gemini_client.transcribe_audio(self.wav, self.language))
        except Exception as exc:  # noqa: BLE001
            log.exception("Transkript hatasi: %s", exc)
            self.error.emit(gemini_client.friendly_error(exc, self.language))


class SpeakWorker(QThread):
    done = pyqtSignal(bool)

    def __init__(self, text: str, language: str):
        super().__init__()
        self.text = text
        self.language = language

    def run(self) -> None:
        try:
            self.done.emit(speech.speak(self.text, self.language))
        except Exception as exc:  # noqa: BLE001
            log.warning("Konusma hatasi: %s", exc)
            self.done.emit(False)


class Controller(QWidget):
    def __init__(self, overlay: Overlay):
        super().__init__()
        self.overlay = overlay
        self.prefs = settings_store.load()
        self.lang = "en" if (self.prefs.get("language") or settings.language) == "en" else "tr"
        self._high_contrast = bool(self.prefs.get("high_contrast"))
        self._large_text = bool(self.prefs.get("large_text"))
        self.hide_text = bool(self.prefs.get("hide_guide_text"))
        self.tts_enabled = True
        self.following = True
        self.busy = False
        self._workers: list[QThread] = []
        self._drag_offset: QPoint | None = None
        self._recorder = speech.Recorder()
        self._last_goal = ""
        self._last_steps: list[dict] = []
        self._history: list[dict] = []
        self._active_goal = ""
        self.skill_manager = skill_sdk.manager
        self.kb = knowledge.kb
        self._current_skill = None
        self._last_external_info: dict = {}
        self._last_external_hwnd = 0
        self._pending_error_goal = ""
        self._error_sig = ""
        self._stuck_hash = ""
        self._stuck_since = 0.0
        self._stuck_prompted = False
        self._request_started = 0.0
        self._guide_active = False
        self._dismiss_gen = 0
        self._task_recorded = False
        self._live_base = None
        self._live_changed_at = 0.0
        self._last_follow_at = 0.0
        self._follow_count = 0
        self._auto_repeat_key = ""
        self._auto_repeat_count = 0
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedWidth(392)
        self._build_ui()
        self._update_texts()
        self.overlay.set_language(self.lang)
        self.overlay.set_hide_text(self.hide_text)
        self.overlay.dismissed.connect(self._clear_answer)
        self._set_status(self._t("ready"))
        self.orb.clicked.connect(self._orb_clicked)
        self._mic_timer = QTimer(self)
        self._mic_timer.timeout.connect(self._check_mic)
        self._watch_timer = QTimer(self)
        self._watch_timer.timeout.connect(self._follow_tick)
        self._watch_timer.start(400)
        self._answer_timer = QTimer(self)
        self._answer_timer.setSingleShot(True)
        self._answer_timer.timeout.connect(self._clear_answer)
        self._fg_timer = QTimer(self)
        self._fg_timer.timeout.connect(self._track_foreground)
        self._fg_timer.start(700)
        self._error_timer = QTimer(self)
        self._error_timer.timeout.connect(self._check_error_window)
        self._error_timer.start(8000)
        self._stuck_timer = QTimer(self)
        self._stuck_timer.timeout.connect(self._check_stuck)
        self._stuck_timer.start(5000)
        self._top_timer = QTimer(self)
        self._top_timer.timeout.connect(self._keep_top)
        self._top_timer.start(700)
        self._setup_shortcuts()
        self._position()
        self._apply_theme()

    def _build_ui(self) -> None:
        self.setStyleSheet("""
            QWidget { color:#f4ede4; font-family:'Segoe UI'; font-size:11px; }
            QLineEdit { background:rgba(255,255,255,0.065); border:1px solid rgba(255,255,255,0.13);
                border-radius:12px; padding:7px 12px; color:#fff8f0; font-size:11px; }
            QLineEdit:focus { border-color:#ffb176; background:rgba(255,255,255,0.085); }
            QPushButton { background:rgba(255,255,255,0.06); border:1px solid rgba(255,255,255,0.11);
                border-radius:11px; padding:5px 9px; color:#e9e1d8; font-size:10px; font-weight:600; }
            QPushButton:hover { background:rgba(255,255,255,0.11); border-color:rgba(255,255,255,0.20); }
            QPushButton:pressed { background:rgba(255,255,255,0.04); }
            QPushButton:disabled { color:#756f69; border-color:rgba(255,255,255,0.06); }
            QPushButton#show_btn { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,
                stop:0 #ffc08a, stop:1 #e98b5c); color:#211712; border:none; font-size:11px; }
            QPushButton#show_btn:hover { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,
                stop:0 #ffcf9e, stop:1 #f39a68); }
            QPushButton#listen_btn { background:rgba(255,177,118,0.10); color:#ffc493;
                border-color:rgba(255,177,118,0.28); }
            QPushButton#listen_btn:hover { background:rgba(255,177,118,0.18); }
            QPushButton#live_btn { color:#ffbf8b; border-color:rgba(255,177,118,0.26); }
            QPushButton#live_btn[off="true"] { color:#8e8984; border-color:rgba(255,255,255,0.09); }
            QPushButton#icon { background:transparent; border:none; color:#b8aea5;
                font-size:10px; font-weight:600; padding:2px 5px; }
            QPushButton#icon:hover { color:#fff4e8; }
            QLabel#title { color:#fff7ee; font-weight:700; letter-spacing:2px; font-size:12px; }
            QLabel#subtitle { color:#a58f7e; font-size:8px; letter-spacing:1.6px; }
            QLabel#status { color:#b9aea4; font-size:9px; }
            QLabel#hint { color:#786f68; font-size:8px; }
        """)
        self.setObjectName("panel")
        self.setAttribute(Qt.WA_StyledBackground, True)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 14)
        root.setSpacing(7)

        header = QHBoxLayout()
        header.setSpacing(10)
        self.orb = OrbWidget(self, 66)
        header.addWidget(self.orb, 0, Qt.AlignVCenter)
        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.title_label = QLabel()
        self.title_label.setObjectName("title")
        self.subtitle_label = QLabel()
        self.subtitle_label.setObjectName("subtitle")
        title_col.addWidget(self.title_label)
        title_col.addWidget(self.subtitle_label)
        header.addLayout(title_col, 1)
        self.settings_btn = QPushButton("Ayar", self)
        self.settings_btn.setObjectName("icon")
        self.settings_btn.setFixedSize(38, 22)
        self.settings_btn.clicked.connect(self._open_settings)
        self.close_btn = QPushButton("×", self)
        self.close_btn.setObjectName("icon")
        self.close_btn.setFixedSize(22, 22)
        self.close_btn.clicked.connect(self._close)
        header.addWidget(self.settings_btn, 0, Qt.AlignTop)
        header.addWidget(self.close_btn, 0, Qt.AlignTop)
        root.addLayout(header)

        self.status_label = QLabel()
        self.status_label.setObjectName("status")
        self.status_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.status_label.setWordWrap(True)
        self.status_label.setFixedHeight(26)
        root.addWidget(self.status_label)

        self.goal_input = QLineEdit()
        self.goal_input.setFixedHeight(34)
        self.goal_input.returnPressed.connect(self._submit_text)
        root.addWidget(self.goal_input)

        row1 = QHBoxLayout()
        row1.setSpacing(7)
        self.show_btn = QPushButton()
        self.show_btn.setObjectName("show_btn")
        self.show_btn.setFixedHeight(32)
        self.show_btn.clicked.connect(self._show_clicked)
        self.listen_btn = QPushButton()
        self.listen_btn.setObjectName("listen_btn")
        self.listen_btn.setFixedHeight(32)
        self.listen_btn.clicked.connect(self._toggle_listen)
        row1.addWidget(self.show_btn, 2)
        row1.addWidget(self.listen_btn, 1)
        root.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(6)
        self.watch_btn = QPushButton()
        self.watch_btn.setObjectName("live_btn")
        self.watch_btn.setFixedHeight(25)
        self.watch_btn.clicked.connect(self._toggle_watch)
        self.voice_btn = QPushButton()
        self.voice_btn.setFixedHeight(25)
        self.voice_btn.clicked.connect(self._toggle_voice)
        self.lang_btn = QPushButton()
        self.lang_btn.setFixedHeight(25)
        self.lang_btn.clicked.connect(self._toggle_language)
        self.hint_label = QLabel()
        self.hint_label.setObjectName("hint")
        self.hint_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row2.addWidget(self.watch_btn)
        row2.addWidget(self.voice_btn)
        row2.addWidget(self.lang_btn)
        row2.addStretch(1)
        row2.addWidget(self.hint_label)
        root.addLayout(row2)

        self._base_css = self.styleSheet()
        self._set_accessible_names()
        self.adjustSize()

    def _set_accessible_names(self) -> None:
        self.orb.setAccessibleName("Nimastro 3B yapay zeka maskotu")
        self.orb.setAccessibleDescription("Ekranı analiz etmek için tıkla")
        self.show_btn.setAccessibleName("Göster")
        self.listen_btn.setAccessibleName("Mikrofonla dinle")
        self.watch_btn.setAccessibleName("Canlı takibi aç veya kapat")
        self.voice_btn.setAccessibleName("Sesi aç veya kapat")
        self.lang_btn.setAccessibleName("Dili değiştir")
        self.settings_btn.setAccessibleName("Ayarlar")
        self.close_btn.setAccessibleName("Kapat")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)


    def showEvent(self, event) -> None:
        super().showEvent(event)
        _exclude_from_capture(self)
        _assert_topmost(self)

    def _keep_top(self) -> None:
        if self.isVisible():
            _assert_topmost(self)
            self.raise_()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(3, 4, -3, -1)
        if getattr(self, "_high_contrast", False):
            p.setBrush(QColor(0, 0, 0, 252))
            p.setPen(QPen(QColor(255, 235, 59, 255), 2.0))
            p.drawRoundedRect(rect, 20, 20)
            return
        shadow = QColor(0, 0, 0, 95)
        p.setPen(Qt.NoPen)
        p.setBrush(shadow)
        p.drawRoundedRect(rect.adjusted(1, 4, -1, 2), 21, 21)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0, QColor(20, 25, 33, 252))
        gradient.setColorAt(0.55, QColor(14, 18, 24, 252))
        gradient.setColorAt(1, QColor(10, 13, 18, 252))
        p.setBrush(QBrush(gradient))
        p.setPen(QPen(QColor(255, 255, 255, 26), 1.0))
        p.drawRoundedRect(rect, 20, 20)
        glow = QRadialGradient(rect.center().x(), rect.top() + 8, 210)
        glow.setColorAt(0, QColor(255, 177, 118, 42))
        glow.setColorAt(1, QColor(255, 177, 118, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(glow))
        p.drawRoundedRect(rect, 20, 20)
        p.setPen(QPen(QColor(255, 221, 190, 38), 1.0))
        p.drawLine(QPointF(rect.left() + 24, rect.top() + 1),
                   QPointF(rect.right() - 24, rect.top() + 1))

    def _t(self, key: str) -> str:
        return STRINGS[self.lang].get(key, key)

    def _update_texts(self) -> None:
        self.title_label.setText(self._t("title"))
        self.subtitle_label.setText(self._t("subtitle"))
        self.goal_input.setPlaceholderText(self._t("goal"))
        self.show_btn.setText(self._t("show"))
        self.listen_btn.setText(self._t("listen"))
        self.watch_btn.setText(self._t("watching") if self.following else self._t("watch"))
        self.voice_btn.setText(self._t("mute") if self.tts_enabled else self._t("muted"))
        self.lang_btn.setText("TR" if self.lang == "en" else "EN")
        self.close_btn.setText("×")
        self.settings_btn.setText("Ayar" if self.lang == "tr" else "Setup")
        self.watch_btn.setProperty("off", "false" if self.following else "true")
        self.watch_btn.style().unpolish(self.watch_btn)
        self.watch_btn.style().polish(self.watch_btn)
        self.hint_label.setText("canlı takip" if self.following and self.lang == "tr"
                                else ("live" if self.following else
                                      ("manuel" if self.lang == "tr" else "manual")))

    def _position(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.move(area.right() - self.width() - 24, area.bottom() - self.height() - 20)
        self.raise_()

    def _set_status(self, text: str) -> None:
        self.status_label.setText(text)

    def _track_foreground(self) -> None:
        info = automation.foreground_info()
        hwnd = info.get("hwnd") or 0
        if not hwnd:
            return
        try:
            own = {int(self.winId()), int(self.overlay.winId())}
        except Exception:  # noqa: BLE001
            own = set()
        if hwnd in own:
            return
        if "nimastro" in (info.get("title") or "").lower():
            return
        if (info.get("process") or "").lower() in ("python.exe", "pythonw.exe"):
            return
        self._last_external_info = info
        self._last_external_hwnd = hwnd

    def _setup_shortcuts(self) -> None:
        bindings = {
            "Alt+1": self._show_clicked,
            "Alt+2": self._toggle_listen,
            "Alt+3": self._toggle_watch,
            "Alt+L": self._toggle_language,
            "Alt+V": self._toggle_voice,
            "Alt+S": self._open_settings,
            "Escape": self._clear_answer,
        }
        for key, callback in bindings.items():
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(callback)

    def _open_settings(self) -> None:
        dialog = settings_dialog.SettingsDialog(self)
        if not dialog.exec_():
            return
        settings_store.save(dialog.values())
        self.prefs = settings_store.load()
        self.lang = "en" if self.prefs.get("language") == "en" else "tr"
        settings.language = self.lang
        self.hide_text = bool(self.prefs.get("hide_guide_text"))
        self.overlay.set_language(self.lang)
        self.overlay.set_hide_text(self.hide_text)
        self._apply_theme()
        self._update_texts()
        self._set_status(self._t("ready"))

    def _apply_theme(self) -> None:
        self._high_contrast = bool(self.prefs.get("high_contrast"))
        self._large_text = bool(self.prefs.get("large_text"))
        extra = ""
        if self._high_contrast:
            extra += """
                QWidget { color:#ffffff; }
                QLineEdit { background:#000000; color:#ffffff;
                    border:2px solid #ffeb3b; }
                QPushButton { background:#000000; color:#ffeb3b;
                    border:2px solid #ffeb3b; }
                QPushButton#show_btn { background:#ffeb3b; color:#000000;
                    border:2px solid #ffffff; }
                QPushButton#icon { background:#000000;
                    color:#ffffff; border:1px solid #ffffff; }
                QLabel#status { color:#ffffff; }
                QLabel#title, QLabel#subtitle { color:#ffeb3b; }
            """
        if self._large_text:
            extra += """
                QWidget { font-size:14px; }
                QLineEdit { font-size:14px; }
                QPushButton { font-size:13px; }
                QLabel#status { font-size:12px; }
                QLabel#title { font-size:12px; }
            """
        if hasattr(self, "_base_css"):
            self.setStyleSheet(self._base_css + extra)
        if hasattr(self, "overlay"):
            self.overlay.set_accessibility(self._large_text, self._high_contrast)
        self.update()

    def _check_error_window(self) -> None:
        if not self.prefs.get("error_watcher") or self.busy:
            return
        info = self._last_external_info or {}
        title = str(info.get("title") or "")
        hwnd = int(info.get("hwnd") or 0)
        if not title or not hwnd:
            return
        folded = _fold(title)
        if "nimastro" in folded:
            return
        keywords = ("hata", "error", "uyari", "warning", "failed", "basarisiz",
                    "exception", "problem", "critical", "kritik")
        if not any(word in folded for word in keywords):
            return
        signature = f"{hwnd}:{title}"
        if signature == self._error_sig:
            return
        self._error_sig = signature
        self._pending_error_goal = f"Bu hata penceresini acikla ve cozum adimlarini goster: {title}"
        self._on_answer(self._t("error_offer"))

    def _check_stuck(self) -> None:
        if (not self.prefs.get("stuck_mode") or self.busy
                or self.overlay.step_count() > 0 or self._recorder.active):
            self._stuck_since = 0.0
            self._stuck_prompted = False
            return
        try:
            import mss

            with mss.mss() as sct:
                shot = sct.grab(sct.monitors[1])
                digest = hashlib.md5(bytes(shot.rgb)).hexdigest()
        except Exception:  # noqa: BLE001
            return
        if digest == self._stuck_hash:
            if not self._stuck_since:
                self._stuck_since = time.time()
            elif time.time() - self._stuck_since >= 20 and not self._stuck_prompted:
                self._stuck_prompted = True
                self._on_answer(self._t("stuck_offer"))
        else:
            self._stuck_hash = digest
            self._stuck_since = 0.0
            self._stuck_prompted = False

    def _run_worker(self, worker: QThread) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda: self._workers.remove(worker)
                                if worker in self._workers else None)
        worker.start()

    def _submit_text(self) -> None:
        self._handle_text(self.goal_input.text().strip())

    def _show_clicked(self) -> None:
        text = self.goal_input.text().strip() or self._last_goal
        self._handle_text(text, force_guide=True)

    def _select_skill(self, text: str):
        info = self._last_external_info or {}
        skill = self.skill_manager.match(
            text, info.get("title", ""), info.get("process", ""))
        self._current_skill = skill
        return skill

    def _skill_context(self) -> str:
        skill = self._current_skill
        return skill.knowledge() if skill else ""

    def _orb_clicked(self) -> None:
        if self._recorder.active:
            self._finish_recording()
            return
        self._show_clicked()

    def _context(self, question: str = "") -> str:
        lines = []
        if self._last_goal:
            lines.append(f"Last goal: {self._last_goal}")
        if self._last_steps:
            steps = "; ".join(str(step.get("instruction", "")) for step in self._last_steps[:4])
            lines.append(f"Last steps: {steps}")
        for item in self._history[-4:]:
            lines.append(f"{item['role']}: {item['text'][:220]}")
        memory = self.kb.context(question, 4)
        if memory:
            lines.append(memory[:2200])
        context = self._skill_context()
        if context:
            lines.append(f"Skill knowledge:\n{context[:1600]}")
        return "\n".join(lines)

    def _append_history(self, role: str, text: str) -> None:
        if not text:
            return
        self._history.append({"role": role, "text": text[:800]})
        self._history = self._history[-10:]

    def _handle_text(self, text: str, force_guide: bool = False) -> None:
        if self.busy:
            self._set_status(self._t("busy"))
            return
        text = (text or "").strip()
        if not text:
            text = self._last_goal or self._t("default_goal")
        self.goal_input.setText(text)
        if not settings.has_keys:
            self._set_status(self._t("no_keys"))
            return
        folded = _fold(text)
        if folded.startswith(("not al", "not ekle", "hatirla:", "not:")):
            content = text.split(":", 1)[1].strip() if ":" in text else re.sub(
                r"^(not al|not ekle|hatirla)\s*", "", text, flags=re.IGNORECASE).strip()
            if not content:
                self._set_status(self._t("note_empty"))
                return
            title = content[:48]
            result = self.kb.add_note(title, content)
            if result.get("success"):
                self._on_answer(self._t("note_saved").format(title=title))
            else:
                self._set_status(f"{self._t('error')}: {result.get('error')}")
            return
        if self._pending_error_goal:
            if any(word in folded for word in ("evet", "yes", "yardim", "help", "tamam")):
                goal = self._pending_error_goal
                self._pending_error_goal = ""
                self._analyze(goal)
                return
            self._pending_error_goal = ""
        self._select_skill(text)
        if _is_completion(text):
            self._verify(text)
            return
        if _is_history(text):
            self._ask(text)
            return
        # Güçlü işaretleme (fiil) varsa rehber önceliklidir; sohbet kelimeleri
        # ("saat", "hava"...) tek başına rehberi ezmesin.
        if force_guide or _is_task_action(text):
            self._analyze(text)
            return
        if _is_chat_topic(text):
            self._ask(text)
            return
        if _is_task(text):
            self._analyze(text)
        else:
            self._ask(text)

    def _analyze(self, goal: str, speak: bool = True, auto: bool = False) -> None:
        if self.busy:
            return
        goal = (goal or self.goal_input.text().strip()
                or self._last_goal or self._t("default_goal"))
        self.goal_input.setText(goal)
        self._active_goal = goal
        self._request_started = time.perf_counter()
        self._answer_timer.stop()
        self._watch_timer.stop()
        self.overlay.clear()
        self._guide_active = False
        if not auto:
            self._follow_count = 0
            self._auto_repeat_key = ""
            self._auto_repeat_count = 0
            self._task_recorded = False
        skill = self._select_skill(goal)
        skill_context = skill.knowledge() if skill else ""
        self._capture_analyze(goal, speak, skill_context, auto)

    def _capture_analyze(self, goal: str, speak: bool, skill_context: str,
                         auto: bool = False) -> None:
        self.busy = True
        self.show_btn.setEnabled(False)
        self._set_status(self._t("thinking"))
        self._track_foreground()
        try:
            monitor = automation.active_monitor(self._last_external_hwnd)
            png = automation.capture_monitor(monitor)
        except Exception as exc:  # noqa: BLE001
            self.busy = False
            self.show_btn.setEnabled(True)
            self._set_status(f"{self._t('error')}: {exc}")
            return
        self.overlay.set_monitor(monitor)
        if not auto:
            self._append_history("user", goal)
        worker = AnalyzeWorker(png, goal, self.lang, skill_context,
                               self._last_external_hwnd, self._recent_context(),
                               origin=(monitor["left"], monitor["top"]))
        worker.result.connect(lambda result: self._on_result(result, speak, auto))
        worker.error.connect(self._on_error)
        self._run_worker(worker)

    def _recent_context(self) -> str:
        lines = []
        if self._last_steps:
            lines.append("Previous step shown: " + "; ".join(
                str(step.get("instruction", "")) for step in self._last_steps[:3]))
        if self._last_goal:
            lines.append(f"Goal: {self._last_goal}")
        for item in self._history[-4:]:
            lines.append(f"{item['role']}: {item['text'][:180]}")
        return "\n".join(lines)

    def _ask(self, question: str) -> None:
        if self.busy:
            return
        self._select_skill(question)
        self._request_started = time.perf_counter()
        self.busy = True
        self.show_btn.setEnabled(False)
        self._answer_timer.stop()
        self.overlay.clear()
        self._set_status(self._t("thinking"))
        self._append_history("user", question)
        worker = AskWorker(question, self.lang, self._context(question))
        worker.result.connect(self._on_answer)
        worker.error.connect(self._on_error)
        self._run_worker(worker)

    def _verify(self, question: str) -> None:
        if self.busy:
            return
        if not self._last_goal:
            self._ask(question)
            return
        self.busy = True
        self._request_started = time.perf_counter()
        self.show_btn.setEnabled(False)
        self._answer_timer.stop()
        self.overlay.clear()
        self._set_status(self._t("checking"))
        try:
            monitor = automation.active_monitor(self._last_external_hwnd)
            png = automation.capture_monitor(monitor)
        except Exception as exc:  # noqa: BLE001
            self.busy = False
            self.show_btn.setEnabled(True)
            self._set_status(f"{self._t('error')}: {exc}")
            return
        self.overlay.set_monitor(monitor)
        self._append_history("user", question)
        worker = VerifyWorker(png, self._last_goal, self._last_steps, self.lang)
        worker.result.connect(self._on_verify)
        worker.error.connect(self._on_error)
        self._run_worker(worker)

    def _on_result(self, result: dict, speak: bool = True,
                   auto: bool = False) -> None:
        done = bool(result.get("done"))
        steps = [] if done else (result.get("steps") or [])
        summary = str(result.get("summary") or "")
        self._last_goal = self._active_goal or self.goal_input.text().strip()
        self._last_steps = steps
        self.overlay.set_language(self.lang)
        self._set_status(self._t("speaking") if (speak and self.tts_enabled)
                         else self._t("thinking"))
        if speak and self.tts_enabled:
            if done:
                self._speak(summary or self._t("done"))
            elif steps:
                self._speak_step(steps[0])
            elif summary:
                self._speak(summary)
        # Sesin sentezlenmeye baslamasiyla yazinin gelmesini dengelemek icin
        # kucuk bir gecikme; ses genelde agdan dolayi 1-3 sn sonra basliyor.
        gen = self._dismiss_gen
        QTimer.singleShot(700, lambda: self._show_guide_later(result, auto, gen))

    def _show_guide_later(self, result: dict, auto: bool, gen: int) -> None:
        """Esc ile temizlendiyse rehberi yeniden acma; yalnizca meşguliyeti bitir."""
        if gen != self._dismiss_gen:
            self.busy = False
            self.show_btn.setEnabled(True)
            return
        self._display_guide(result, auto)

    def _log_latency(self, label: str) -> None:
        if self._request_started:
            elapsed = time.perf_counter() - self._request_started
            log.info("Nimastro latency (%s): %.2f sn", label, elapsed)
            telemetry.record("latency", label=label, seconds=round(elapsed, 2),
                             language=self.lang)
            self._request_started = 0.0

    def _display_guide(self, result: dict, auto: bool = False) -> None:
        self.busy = False
        self.show_btn.setEnabled(True)
        self.overlay.set_language(self.lang)
        done = bool(result.get("done"))
        steps = [] if done else (result.get("steps") or [])
        first = steps[0] if steps else None
        self._last_goal = self._active_goal or self.goal_input.text().strip()
        if done or not first:
            summary = str(result.get("summary") or self._t("done"))
            self._finish_guide(summary, speak=False)
            return

        instruction = str(first.get("instruction") or "")
        if auto:
            key = _fold(instruction + "|" + str(first.get("target") or ""))
            if key == self._auto_repeat_key:
                self._auto_repeat_count += 1
            else:
                self._auto_repeat_key = key
                self._auto_repeat_count = 0
            if self._auto_repeat_count >= 2:
                self._finish_guide(self._t("stuck_repeat"), speak=True)
                return

        display = {"title": result.get("title") or "Nimastro",
                   "summary": result.get("summary") or "",
                   "steps": [first],
                   "tip": result.get("tip") or ""}
        self.overlay.set_result(display)
        self._last_steps = steps
        self._guide_active = True
        prefix = f"{self._current_skill.name} · " if self._current_skill else ""
        self._set_status(prefix + instruction[:150])
        self._append_history("assistant", instruction)
        self._prime_live()
        self._answer_timer.start(45000)
        if not self._task_recorded:
            try:
                self.kb.remember_task(self._last_goal, steps,
                                      result.get("summary", ""))
                self._task_recorded = True
            except Exception:  # noqa: BLE001
                pass
        self._log_latency("guide")
        if self.following:
            self._watch_timer.start(400)

    def _finish_guide(self, summary: str, speak: bool = True) -> None:
        summary = (summary or self._t("done")).strip()
        self.busy = False
        self.show_btn.setEnabled(True)
        self._guide_active = False
        self._last_steps = []
        self._watch_timer.stop()
        self._live_base = None
        self._live_changed_at = 0.0
        self.overlay.set_language(self.lang)
        self.overlay.set_result({"title": "Nimastro", "summary": summary,
                                 "steps": [], "tip": ""})
        self._set_status(summary[:180])
        self._append_history("assistant", summary)
        self._log_latency("guide")
        self._answer_timer.start(12000)
        if not self._task_recorded:
            try:
                self.kb.remember_task(self._last_goal, [], summary)
                self._task_recorded = True
            except Exception:  # noqa: BLE001
                pass
        if speak and self.tts_enabled:
            self._speak(summary)


    def _on_answer(self, answer: str) -> None:
        answer = (answer or "").strip() or self._t("no_speech")
        self._set_status(self._t("speaking") if self.tts_enabled else self._t("thinking"))
        if self.tts_enabled:
            self._speak(answer)
        gen = self._dismiss_gen
        QTimer.singleShot(700, lambda: self._display_answer(answer, gen))

    def _display_answer(self, answer: str, gen: int | None = None) -> None:
        if gen is not None and gen != self._dismiss_gen:
            self.busy = False
            self.show_btn.setEnabled(True)
            return
        self.busy = False
        self.show_btn.setEnabled(True)
        self._guide_active = False
        self._watch_timer.stop()
        self._append_history("assistant", answer)
        self.overlay.set_language(self.lang)
        self.overlay.set_result({"title": "Nimastro", "summary": answer,
                                 "steps": [], "tip": ""})
        self._set_status(answer[:160])
        self._log_latency("answer")
        self._answer_timer.start(15000)

    def _on_verify(self, result: dict) -> None:
        answer = str(result.get("answer") or "").strip() or self._t("ready")
        spoken = answer
        if (not result.get("done")) and result.get("next_step"):
            spoken = (answer + " " + str(result.get("next_step"))).strip()
        self._set_status(self._t("speaking") if self.tts_enabled else self._t("checking"))
        self._watch_timer.stop()
        if self.tts_enabled:
            self._speak(spoken)
        gen = self._dismiss_gen
        QTimer.singleShot(700, lambda: self._display_verify(result, answer, gen))

    def _display_verify(self, result: dict, answer: str,
                        gen: int | None = None) -> None:
        if gen is not None and gen != self._dismiss_gen:
            self.busy = False
            self.show_btn.setEnabled(True)
            return
        self.busy = False
        self.show_btn.setEnabled(True)
        self._guide_active = False
        self._watch_timer.stop()
        self._append_history("assistant", answer)
        self.overlay.set_language(self.lang)
        if (not result.get("done")) and result.get("bbox"):
            instruction = (answer + " " + str(result.get("next_step") or "")).strip()
            step = {"no": 1, "instruction": instruction or answer,
                    "target": "", "bbox": result.get("bbox"), "mark": "circle",
                    "shape": "rect"}
            self.overlay.set_result({"title": "Nimastro", "summary": answer,
                                     "steps": [step], "tip": ""})
        else:
            self.overlay.set_result({"title": "Nimastro", "summary": answer,
                                     "steps": [], "tip": ""})
        self._set_status(answer[:160])
        self._log_latency("verify")
        self._answer_timer.start(15000)

    def _clear_answer(self) -> None:
        self._dismiss_gen += 1
        self._guide_active = False
        self._watch_timer.stop()
        self._live_base = None
        self._live_changed_at = 0.0
        self.overlay.clear()
        self._set_status(self._t("ready"))

    def _on_error(self, message: str) -> None:
        self.busy = False
        self.show_btn.setEnabled(True)
        self._guide_active = False
        self._watch_timer.stop()
        telemetry.record("error", message=str(message)[:200], language=self.lang)
        self._set_status(f"{self._t('error')}: {message}")

    def _screen_sample(self):
        try:
            import mss
            from PIL import Image

            spec = automation.active_monitor()
            grab = {"left": int(spec["left"]), "top": int(spec["top"]),
                    "width": int(spec["width"]), "height": int(spec["height"])}
            with mss.mss() as sct:
                shot = sct.grab(grab)
            image = Image.frombytes("RGB", shot.size, shot.rgb)
            return image.resize((96, 54), Image.BILINEAR).convert("L")
        except Exception:  # noqa: BLE001
            return None

    def _screen_changed(self, old, new) -> bool:
        try:
            from PIL import ImageChops

            diff = ImageChops.difference(old, new)
            histogram = diff.histogram()
            total = sum(histogram) or 1
            changed = sum(histogram[22:])
            return changed / total > 0.007
        except Exception:  # noqa: BLE001
            return False

    def _prime_live(self) -> None:
        self._live_base = self._screen_sample()
        self._live_changed_at = 0.0

    def _follow_tick(self) -> None:
        if (not self.following or not self._guide_active or self.busy
                or self._recorder.active):
            return
        now = time.monotonic()
        if now - self._last_follow_at < 1.8:
            return
        sample = self._screen_sample()
        if sample is None:
            return
        if self._live_base is None:
            self._live_base = sample
            return
        if self._screen_changed(self._live_base, sample):
            self._live_changed_at = now
            self._live_base = sample
        elif self._live_changed_at and now - self._live_changed_at >= 0.5:
            self._watch_timer.stop()
            self._last_follow_at = now
            self._live_changed_at = 0.0
            self._set_status(self._t("following"))
            QTimer.singleShot(250, self._follow_refresh)

    def _goal_reached_by_title(self) -> str:
        goal = _fold(self._last_goal)
        match = re.search(r"\b(html|css|js|py|txt|md|json|cs|java|cpp)\b", goal)
        if not match:
            return ""
        ext = match.group(1)
        title = _fold(str((self._last_external_info or {}).get("title", "")))
        if f".{ext}" not in title:
            return ""
        previous = _fold(" ".join(str(step.get("instruction", ""))
                                  for step in self._last_steps))
        if any(word in previous for word in ("save", "kaydet", "farkli kaydet")):
            return ext
        return ""

    def _follow_refresh(self) -> None:
        if (not self.following or not self._guide_active or self.busy
                or self._recorder.active):
            if self._guide_active and self.following:
                self._watch_timer.start(400)
            return
        ext = self._goal_reached_by_title()
        if ext:
            message = (f"{ext.upper()} dosyası hazır görünüyor efendim."
                       if self.lang == "tr"
                       else f"The {ext.upper()} file looks ready.")
            self._finish_guide(message, speak=True)
            return
        if self._follow_count >= 8:
            self._finish_guide(self._t("follow_limit"), speak=True)
            return
        self._follow_count += 1
        log.info("Canli takip: ekran degisti, yeni adim (%d).", self._follow_count)
        self._analyze(self._last_goal, speak=True, auto=True)

    def _speak_step(self, step: dict) -> None:
        text = step.get("instruction") or step.get("target") or ""
        if text:
            self._speak(text)

    def _speak(self, text: str) -> None:
        if not self.tts_enabled or not text:
            return
        speech.stop_speaking()
        worker = SpeakWorker(text, self.lang)
        self._run_worker(worker)

    def _toggle_listen(self) -> None:
        if self._recorder.active:
            self._finish_recording()
            return
        self._start_recording()

    def _start_recording(self) -> None:
        speech.stop_speaking()  # Nimastro kendi sesini mikrofonla almasin
        try:
            self._recorder.start()
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"{self._t('mic_missing')}: {exc}")
            return
        self.listen_btn.setText(self._t("stop"))
        self._set_status(self._t("listening"))
        self._mic_timer.start(200)

    def _check_mic(self) -> None:
        if not self._recorder.active:
            self._mic_timer.stop()
            return
        if self._recorder.should_auto_stop():
            self._finish_recording()

    def _finish_recording(self) -> None:
        self._mic_timer.stop()
        self.listen_btn.setText(self._t("listen"))
        try:
            wav = self._recorder.stop()
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"{self._t('error')}: {exc}")
            return
        if not wav:
            self._set_status(self._t("no_speech"))
            return
        self._set_status(self._t("transcribing"))
        worker = TranscribeWorker(wav, self.lang)
        worker.result.connect(self._on_transcript)
        worker.error.connect(self._on_error)
        self._run_worker(worker)

    def _on_transcript(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            self._set_status(self._t("no_speech"))
            return
        self.goal_input.setText(text)
        self._handle_text(text)

    def _toggle_watch(self) -> None:
        self.following = not self.following
        if self.following:
            self._set_status(self._t("live_on"))
            if self._guide_active:
                self._prime_live()
                self._watch_timer.start(400)
        else:
            self._watch_timer.stop()
            self._set_status(self._t("live_off"))
        self._update_texts()

    def _toggle_voice(self) -> None:
        self.tts_enabled = not self.tts_enabled
        if not self.tts_enabled:
            speech.stop_speaking()
        self._update_texts()

    def _toggle_language(self) -> None:
        self.lang = "en" if self.lang == "tr" else "tr"
        self.overlay.set_language(self.lang)
        self._update_texts()
        self._set_status(self._t("ready"))

    def _close(self) -> None:
        self._watch_timer.stop()
        self._mic_timer.stop()
        self._answer_timer.stop()
        self._fg_timer.stop()
        self._error_timer.stop()
        self._stuck_timer.stop()
        self._top_timer.stop()
        try:
            if self._recorder.active:
                self._recorder.stop()
        except Exception:  # noqa: BLE001
            pass
        speech.stop_speaking()
        # Calisan worker'larin thread'ini kapatmadan once bekle
        # (QThread: Destroyed while running hatasi / kapanis cokmesi onlenir).
        for worker in list(self._workers):
            try:
                worker.wait(2500)
            except Exception:  # noqa: BLE001
                pass
        self._workers.clear()
        self.overlay.close()
        QApplication.quit()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None


def _auto_update_check() -> None:
    info = updater.check()
    if not info:
        return
    QMessageBox.information(
        None, "Nimastro Güncellemesi",
        f"Yeni sürüm: {info.get('version')} (mevcut {info.get('current')})\n"
        f"{info.get('notes', '')}\n\n{info.get('url', '')}",
    )


def main() -> int:
    _enable_dpi()
    app = QApplication(sys.argv)
    app.setApplicationName("Nimastro")
    icon_path = BASE_DIR / "assets" / "nimastro.ico"
    if icon_path.is_file():
        from PyQt5.QtGui import QIcon

        app.setWindowIcon(QIcon(str(icon_path)))
    prefs = settings_store.load()
    if not prefs.get("onboarding_done"):
        dialog = onboarding.OnboardingDialog()
        accepted = bool(dialog.exec_())
        if accepted:
            dialog.save()
            if dialog.api_key.text().strip():
                key = dialog.api_key.text().strip()
                if key not in settings.gemini_keys:
                    settings.gemini_keys.insert(0, key)
            settings.language = str(dialog.lang.currentData())
            settings.voice_tr = str(dialog.voice.currentData())
        else:
            settings_store.save({"onboarding_done": True})
        prefs = settings_store.load()
    settings.language = prefs.get("language", settings.language)
    speech.ensure_mixer()
    overlay = Overlay()
    overlay.show()
    controller = Controller(overlay)
    controller.show()
    controller.raise_()
    if prefs.get("auto_update_check"):
        QTimer.singleShot(4000, _auto_update_check)
    log.info("Nimastro basladi (dil=%s, anahtar=%d).",
             controller.lang, len(settings.gemini_keys))
    return app.exec_()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        log.exception("Nimastro beklenmeyen hata")
        raise
