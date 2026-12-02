"""Nimastro ses motoru — mikrofon kaydi, transkript icin WAV ve kadin TTS."""
from __future__ import annotations

import asyncio
import io
import logging
import threading
import time
import wave

import numpy as np
import pygame
import sounddevice as sd

from config import settings

log = logging.getLogger("nimastro.speech")

SAMPLE_RATE = 16000
CHANNELS = 1
SILENCE_SECONDS = 1.6
MAX_RECORD_SECONDS = 14.0
_SPEECH_RMS = 320.0


class Recorder:
    """16 kHz mono WAV kaydedici; sessizlikte otomatik durur."""

    def __init__(self) -> None:
        self._stream = None
        self._chunks: list[bytes] = []
        self._started = 0.0
        self._has_speech = False
        self._last_loud = 0.0
        self._lock = threading.Lock()

    def _callback(self, indata, frames, time_info, status) -> None:
        if status:
            log.debug("sounddevice: %s", status)
        data = bytes(indata)
        with self._lock:
            self._chunks.append(data)
            try:
                rms = float(np.sqrt(np.mean(np.square(
                    np.frombuffer(data, dtype=np.int16).astype(np.float32))))) 
            except Exception:  # noqa: BLE001
                rms = 0.0
            if rms >= _SPEECH_RMS:
                self._has_speech = True
                self._last_loud = time.monotonic()

    def start(self) -> None:
        if self._stream is not None:
            return
        self._chunks = []
        self._has_speech = False
        self._started = time.monotonic()
        self._last_loud = self._started
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=CHANNELS, dtype="int16",
            callback=self._callback,
        )
        self._stream.start()

    @property
    def active(self) -> bool:
        return self._stream is not None

    @property
    def duration(self) -> float:
        return time.monotonic() - self._started if self._started else 0.0

    def should_auto_stop(self) -> bool:
        if self._stream is None:
            return False
        elapsed = time.monotonic() - self._started
        if elapsed >= MAX_RECORD_SECONDS:
            return True
        if self._has_speech and time.monotonic() - self._last_loud > SILENCE_SECONDS:
            return True
        if not self._has_speech and elapsed > 5.0:
            return True
        return False

    def stop(self) -> bytes:
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            raw = b"".join(self._chunks)
            self._chunks = []
        if not raw:
            return b""
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(CHANNELS)
            wav.setsampwidth(2)
            wav.setframerate(SAMPLE_RATE)
            wav.writeframes(raw)
        return buffer.getvalue()


_mixer_ready = False
_play_lock = threading.Lock()


def ensure_mixer() -> bool:
    global _mixer_ready
    if _mixer_ready:
        return True
    try:
        pygame.mixer.init()
        _mixer_ready = True
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("Ses cihazi baslatilamadi: %s", exc)
        return False


async def _synthesize(text: str, voice: str, rate: str, pitch: str) -> bytes:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    buffer = bytearray()
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            buffer.extend(chunk["data"])
    return bytes(buffer)


def synthesize(text: str, language: str) -> bytes:
    text = (text or "").strip()[:480]
    if not text:
        return b""
    voice = settings.voice_for(language)
    try:
        return asyncio.run(_synthesize(text, voice, settings.tts_rate, settings.tts_pitch))
    except Exception as exc:  # noqa: BLE001
        log.warning("TTS hatasi: %s", exc)
        return b""


def speak(text: str, language: str) -> bool:
    """Metni Nimastro'nun kadin sesiyle oynatir (kisa sureli bloklar)."""
    if not text:
        return False
    with _play_lock:
        audio = synthesize(text, language)
        if audio and ensure_mixer():
            try:
                pygame.mixer.music.load(io.BytesIO(audio))
                pygame.mixer.music.play()
                return True
            except Exception as exc:  # noqa: BLE001
                log.warning("MP3 oynatilamadi: %s", exc)
    # Son care: Windows SAPI - dili bilen sesi sec (Turkce istekte Turkce ses).
    try:
        import win32com.client

        speaker = win32com.client.Dispatch("SAPI.SpVoice")
        want_tr = language != "en"
        chosen = _sapi_voice_for(speaker, want_tr)
        if chosen is not None:
            speaker.Voice = chosen
        elif want_tr:
            log.warning("SAPI'de Turkce ses bulunamadi; varsayilan ses kullaniliyor.")
        speaker.Speak(text)
        return True
    except Exception:  # noqa: BLE001
        return False


def _sapi_voice_for(speaker, want_tr: bool):
    """SAPI ses koleksiyonundan dile uygun ilk sesi bulur; yoksa None."""
    try:
        voices = speaker.GetVoices()
        count = int(voices.Count)
    except Exception:  # noqa: BLE001
        return None
    for index in range(count):
        try:
            voice = voices.Item(index)
            lang = str(voice.GetAttribute("Language") or "").lower()
        except Exception:  # noqa: BLE001
            continue
        if want_tr:
            if lang.startswith("41f") or lang.startswith("tr"):
                return voice
        else:
            if lang.startswith(("409", "809", "c09", "en")):
                return voice
    return None


def stop_speaking() -> None:
    try:
        if _mixer_ready:
            pygame.mixer.music.stop()
    except Exception:  # noqa: BLE001
        pass
