"""Nimastro Gemini istemcisi — ekran analizi ve ses transkripti.

- Anahtarlari Nimastro/.env dosyasindan okur.
- Ucretsiz kota (dakikada 15 istek/anahtar) icin anahtar basina hiz siniri,
  429'da retryDelay kadar dinlenme ve siradaki anahtara gecis vardir.
- Ekran analizi JSON dondurur: baslik/ozet/adimlar (hedef kutusu ile).
"""
from __future__ import annotations

import io
import json
import logging
import re
import threading
import time

from config import settings

log = logging.getLogger("nimastro.gemini")

_lock = threading.Lock()
_clients: dict[int, object] = {}
_last_used: dict[int, float] = {}
_cooldown: dict[int, float] = {}
_RETRY_RE = re.compile(r"retry in ([\d.]+)\s*s", re.IGNORECASE)
_RETRY_RE2 = re.compile(r"retryDelay'?:\s*'?(\d+)s", re.IGNORECASE)
_JSON_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def _client(index: int):
    keys = settings.gemini_keys
    if not keys:
        raise RuntimeError(
            "Gemini anahtari bulunamadi. Nimastro/.env icine GEMINI_API_KEY_1 "
            "ekleyin (.env.example'a bakin)."
        )
    if index >= len(keys):
        raise RuntimeError("Gecersiz anahtar indeksi.")
    with _lock:
        if index not in _clients:
            from google import genai

            _clients[index] = genai.Client(api_key=keys[index])
        return _clients[index]


def _retry_delay(exc: Exception) -> float:
    text = str(exc)
    match = _RETRY_RE.search(text) or _RETRY_RE2.search(text)
    delay = float(match.group(1)) if match else (
        60.0 if "RESOURCE_EXHAUSTED" in text.upper() else 5.0
    )
    return max(3.0, min(120.0, delay))


def _is_model_error(exc: Exception) -> bool:
    upper = str(exc).upper()
    return "MODEL" in upper and any(token in upper for token in (
        "NOT_FOUND", "404", "NOT FOUND", "DOES NOT EXIST", "NOT SUPPORTED"))


def _failover(call_fn, model_index: int = 0):
    models = settings.models or [settings.model]
    model_index = min(model_index, len(models) - 1)
    settings.model = models[model_index]
    keys = settings.gemini_keys
    if not keys:
        raise RuntimeError(
            "Gemini anahtari yok. Nimastro/.env icine GEMINI_API_KEY_1 ekleyin."
        )
    interval = max(0.0, settings.key_interval)
    last_exc: Exception | None = None
    waits: list[float] = []
    while True:
        now = time.time()
        waits = []
        for index in range(len(keys)):
            with _lock:
                ready = max(_last_used.get(index, 0.0) + interval,
                            _cooldown.get(index, 0.0))
            if ready > now:
                waits.append(ready - now)
                continue
            with _lock:
                _last_used[index] = now
            try:
                return call_fn(_client(index), index)
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                log.warning("Gemini key #%d hata: %s", index + 1, str(exc)[:300])
                if _is_model_error(exc):
                    if model_index + 1 < len(models):
                        log.warning("Model fallback: %s -> %s",
                                    models[model_index], models[model_index + 1])
                        with _lock:
                            _cooldown.clear()
                        return _failover(call_fn, model_index + 1)
                    raise
                upper = str(exc).upper()
                if "429" in upper or "RESOURCE_EXHAUSTED" in upper:
                    delay = _retry_delay(exc)
                    with _lock:
                        _cooldown[index] = time.time() + delay
                elif "503" in upper or "UNAVAILABLE" in upper:
                    with _lock:
                        _cooldown[index] = time.time() + 3.0
                continue
        if waits and min(waits) <= max(0.0, settings.max_wait):
            time.sleep(min(waits) + 0.05)
            continue
        if model_index + 1 < len(models):
            log.warning("Model fallback (kota): %s -> %s",
                        models[model_index], models[model_index + 1])
            with _lock:
                _cooldown.clear()
            return _failover(call_fn, model_index + 1)
        break
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("Tum Gemini anahtarlari kota nedeniyle bekliyor; biraz sonra dene.")


def _optimize(png: bytes) -> tuple[bytes, str]:
    from PIL import Image

    image = Image.open(io.BytesIO(png)).convert("RGB")
    width, height = image.size
    limit = 1800
    if max(width, height) > limit:
        ratio = limit / float(max(width, height))
        image = image.resize((int(width * ratio), int(height * ratio)), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=86, optimize=True)
    return buffer.getvalue(), "image/jpeg"


def _balanced(text: str, start: int) -> str | None:
    stack = []
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "{[":
            stack.append(char)
        elif char in "}]":
            if not stack:
                return None
            opening = stack.pop()
            if (opening == "{" and char != "}") or (opening == "[" and char != "]"):
                return None
            if not stack:
                return text[start:index + 1]
    return None


def _extract_json(text: str):
    if not text:
        return None
    chunks = [match.group(1) for match in _JSON_FENCE.finditer(text)] + [text]
    for chunk in chunks:
        cleaned = chunk.strip().lstrip("\ufeff")
        for index, char in enumerate(cleaned):
            if char not in "{[":
                continue
            candidate = _balanced(cleaned, index)
            if not candidate:
                continue
            for attempt in (candidate, re.sub(r",\s*([}\]])", r"\1", candidate)):
                try:
                    return json.loads(attempt)
                except (ValueError, TypeError):
                    continue
    return None


def _bbox(value, width: int, height: int) -> list[float] | None:
    if value is None:
        return None
    if isinstance(value, dict):
        keys = {str(k).lower(): v for k, v in value.items()}
        try:
            nums = [keys["ymin"], keys["xmin"], keys["ymax"], keys["xmax"]]
        except KeyError:
            try:
                nums = [keys["y1"], keys["x1"], keys["y2"], keys["x2"]]
            except KeyError:
                return None
    elif isinstance(value, (list, tuple)) and len(value) >= 4:
        nums = list(value[:4])
    else:
        return None
    try:
        nums = [float(n) for n in nums]
        if max(nums) <= 1.0:
            nums = [n * 1000 for n in nums]
        elif max(nums) > 1000.5:
            nums = [nums[0] / max(height, 1) * 1000, nums[1] / max(width, 1) * 1000,
                    nums[2] / max(height, 1) * 1000, nums[3] / max(width, 1) * 1000]
    except (TypeError, ValueError):
        return None
    ymin, xmin, ymax, xmax = nums
    if ymax < ymin:
        ymin, ymax = ymax, ymin
    if xmax < xmin:
        xmin, xmax = xmax, xmin
    ymin, xmin = max(0, ymin), max(0, xmin)
    ymax, xmax = min(1000, ymax), min(1000, xmax)
    if xmax - xmin < 1 or ymax - ymin < 1:
        return None
    return [round(v, 1) for v in (ymin, xmin, ymax, xmax)]


def _normalize(data, width: int, height: int) -> dict:
    if not isinstance(data, dict):
        return {"title": "Nimastro", "summary": "", "steps": [],
                "tip": "", "done": False}
    title = data.get("title") or data.get("baslik") or "Nimastro"
    summary = data.get("summary") or data.get("ozet") or ""
    tip = data.get("tip") or data.get("ipucu") or ""
    raw_steps = data.get("steps") or data.get("adimlar") or []
    steps = []
    if isinstance(raw_steps, list):
        for index, item in enumerate(raw_steps[:6], start=1):
            if isinstance(item, str):
                steps.append({"no": index, "instruction": item, "target": "",
                              "bbox": None})
                continue
            if not isinstance(item, dict):
                continue
            instruction = (item.get("instruction") or item.get("aciklama")
                           or item.get("text") or "")
            target = item.get("target") or item.get("hedef") or ""
            bbox = _bbox(item.get("bbox_2d") or item.get("bbox") or item.get("kutu"),
                         width, height)
            if instruction or bbox:
                steps.append({"no": len(steps) + 1, "instruction": instruction,
                              "target": target, "bbox": bbox})
    done_value = data.get("done")
    if done_value is None:
        done_value = data.get("tamam")
    done = done_value is True or str(done_value).lower() in (
        "true", "1", "yes", "evet")
    return {"title": str(title), "summary": str(summary),
            "steps": steps, "tip": str(tip), "done": done}


def _language_name(language: str) -> str:
    return "English" if language == "en" else "Turkish"


def analyze_screen(png: bytes, goal: str, language: str,
                   skill_context: str = "", context: str = "") -> dict:
    """Ekran goruntusunu Gemini multimodal ile yorumlar; adim + hedef kutulari doner."""
    from google.genai import types

    from PIL import Image

    width, height = Image.open(io.BytesIO(png)).size
    image_bytes, mime_type = _optimize(png)
    goal = (goal or "").strip()
    prompt = (
        "You are NIMASTRO, a friendly on-screen coach. Look at the screenshot and "
        "help the user accomplish their goal step by step. Do not click anything; "
        "only point and explain.\n"
        f"GOAL: {goal or 'The user is stuck; explain the next useful action on screen.'}\n"
        f"SKILL KNOWLEDGE:\n{skill_context[:3500]}\n"
        f"RECENT CONTEXT:\n{context[:1800]}\n"
        "Return ONLY one JSON object, no markdown, with this shape:\n"
        '{"done":false,"title":"short title","summary":"1-2 sentence overview","steps":'
        '[{"instruction":"what to do (short, clear)","target":"visible target name",'
        '"bbox_2d":[ymin,xmin,ymax,xmax] or null}],'
        '"tip":"one practical tip"}\n'
        "Rules: you are a COACH, not an operator. You NEVER act: you cannot "
        "click, type, open or change anything on screen. Return EXACTLY ONE "
        "step: the immediate next action FOR THE USER to perform on the CURRENT "
        "screen. Never write phrases like 'I will open it', 'Tamam açıyorum', "
        "'yapıyorum' or 'shutting it down for you' — always instruct the user. "
        "Do not list future steps. If recent context shows a step was "
        "already completed and its target is gone, move to the next action. "
        "If the goal is already achieved on this screen, set done=true, "
        "steps=[], and put the confirmation in summary. Do not keep guiding "
        "after the goal is done. "
        "When the goal is creating a file, use the user's exact requested extension "
        "and filename; never silently choose .txt. In a Save As dialog, explicitly "
        "say to type the full name with that extension, choose All Files if needed, "
        "and verify the saved tab/filename before saying done. "
        "If the goal is to open/start an application, point at the exact place "
        "the user must click (Start menu, search box, taskbar or desktop icon); "
        "if none is visible, use null bbox and say where to find it. "
        "bbox_2d order is STRICTLY [ymin, xmin, ymax, xmax] = [top, left, "
        "bottom, right], normalized 0-1000, tightly around ONE clickable UI "
        "element; if you are not highly confident about the exact element, "
        "return null bbox instead of guessing — never point at a random or "
        "irrelevant area; if there is no visible target use null; "
        "if a menu/dialog is open, target the item INSIDE it, not the taskbar or "
        "system tray behind it; prefer the element whose visible text matches the "
        "target; never box a large region when a small button/icon is meant; "
        "the Nimastro control panel, ribbon orb and its buttons (Goster/Dinle/Canli/Ses/TR-EN/Ayar) "
        "are YOUR OWN UI: never target them and never tell the user to click them; "
        "if the only match is Nimastro's own UI, return a step with null bbox and "
        "explain the real task instead; "
        f"write all human-readable text in {_language_name(language)}."
    )

    def call(client, index):
        return client.models.generate_content(
            model=settings.model,
            contents=[types.Content(
                role="user",
                parts=[types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                       types.Part.from_text(text=prompt)],
            )],
            config=types.GenerateContentConfig(temperature=0.2),
        )

    response = _failover(call)
    text = (getattr(response, "text", None) or "").strip()
    payload = _extract_json(text)
    if not isinstance(payload, dict):
        # JSON cozulemedi: modelin cevabini goster, "hedefe ulasildi" deme.
        fallback = ("Ekranı yorumlayamadım; lütfen tekrar dene."
                    if language != "en" else
                    "I could not read the screen; please try again.")
        return {"title": "Nimastro",
                "summary": (text[:500] if text else fallback),
                "steps": [], "tip": "", "done": False, "raw": text[:300]}
    result = _normalize(payload, width, height)
    result["raw"] = ""
    return result


def transcribe_audio(wav_bytes: bytes, language: str = "tr") -> str:
    """Mikrofon kaydini Gemini ile metne cevirir (TR/EN otomatik)."""
    from google.genai import types

    def call(client, index):
        return client.models.generate_content(
            model=settings.model,
            contents=[types.Content(role="user", parts=[
                types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
                types.Part.from_text(
                    text=("Transcribe this speech exactly. Auto-detect Turkish or "
                          "English. Return only the transcript, no comments.")),
            ])],
            config=types.GenerateContentConfig(temperature=0.0),
        )

    response = _failover(call)
    return (getattr(response, "text", None) or "").strip()


def ask_text(question: str, language: str, context: str = "") -> str:
    """Normal sohbet/soru: ekran gormeden dogal dilde cevap."""
    from google.genai import types

    prompt = (
        "You are Nimastro, a warm, concise desktop assistant. The user is asking "
        "a normal question or chatting; do NOT turn it into a screen tutorial "
        "unless they ask. Use the short context if relevant. Reply in "
        f"{_language_name(language)} only, naturally and briefly.\n"
        f"CONTEXT:\n{context}\n\nUSER: {question}"
    )

    def call(client, index):
        return client.models.generate_content(
            model=settings.model,
            contents=[types.Content(role="user",
                                    parts=[types.Part.from_text(text=prompt)])],
            config=types.GenerateContentConfig(temperature=0.4),
        )

    response = _failover(call)
    return (getattr(response, "text", None) or "").strip()


def verify_completion(png: bytes, goal: str, steps: list[dict], language: str) -> dict:
    """Son gorevin ekranda tamamlanip tamamlanmadigini dogrular."""
    from google.genai import types
    from PIL import Image

    width, height = Image.open(io.BytesIO(png)).size
    image_bytes, mime_type = _optimize(png)
    step_text = "\n".join(
        f"{idx + 1}. {step.get('instruction', '')}" for idx, step in enumerate(steps or [])
    )
    prompt = (
        "You are NIMASTRO. The user followed a previous task and is asking "
        "'is it done?'. Look at the screenshot and verify the goal. Be honest; "
        "do not claim success if it is not visible.\n"
        f"GOAL: {goal}\nSTEPS:\n{step_text or '(no recorded steps)'}\n"
        "Return ONLY JSON: "
        '{"done": true|false, "answer": "natural confirmation/status", '
        '"next_step": "what to do if not done (empty if done)", '
        '"bbox_2d": [ymin,xmin,ymax,xmax] or null}\n'
        f"Write answer/next_step in {_language_name(language)}. bbox_2d is "
        "normalized 0-1000 and should point to the next target if not done."
    )

    def call(client, index):
        return client.models.generate_content(
            model=settings.model,
            contents=[types.Content(role="user", parts=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                types.Part.from_text(text=prompt),
            ])],
            config=types.GenerateContentConfig(temperature=0.1),
        )

    response = _failover(call)
    text = (getattr(response, "text", None) or "").strip()
    payload = _extract_json(text)
    if not isinstance(payload, dict):
        fallback = ("Ekranı kontrol edemedim; tekrar dene."
                    if language != "en" else
                    "I could not check the screen; try again.")
        return {"done": False, "answer": text[:500] or fallback,
                "next_step": "", "bbox": None}
    bbox = _bbox(payload.get("bbox_2d"), width, height)
    return {
        "done": bool(payload.get("done", False)),
        "answer": str(payload.get("answer") or payload.get("summary") or ""),
        "next_step": str(payload.get("next_step") or ""),
        "bbox": bbox,
    }


def friendly_error(exc: Exception, language: str = "tr") -> str:
    text = str(exc)
    upper = text.upper()
    en = language == "en"
    if "429" in upper or "RESOURCE_EXHAUSTED" in upper:
        return ("Gemini ücretsiz kotası doldu (dakikada 15 istek). Biraz bekleyip "
                "tekrar dene." if not en else
                "Gemini free quota is used up (15 req/min). Wait a bit and retry.")
    if "API key" in text or "API_KEY" in text or "INVALID_ARGUMENT" in text:
        return ("Gemini API anahtarı geçersiz. Nimastro/.env anahtarlarını kontrol et."
                if not en else
                "Invalid Gemini API key. Check the keys in Nimastro/.env.")
    if "timeout" in text.lower() or "timed out" in text.lower():
        return ("Gemini zaman aşımına uğradı; tekrar dene." if not en
                else "Gemini timed out; try again.")
    return (f"Gemini hatası: {text[:200]}" if not en
            else f"Gemini error: {text[:200]}")
