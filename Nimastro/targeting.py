"""Hedefleme: UI Automation + Tesseract OCR ile Gemini kutusunu hassaslaştırma."""
from __future__ import annotations

import difflib
import io
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

log = logging.getLogger("nimastro.targeting")

_TESS_BINARY: str | None = None
_OWN_UI = {"nimastro", "goster", "göster", "dinle", "izle", "ses", "tr", "en",
           "sessiz", "göster", "show", "listen", "watch", "voice"}
_TR_FOLD = str.maketrans({
    "ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
    "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c",
})


def _fold(text: str) -> str:
    return " ".join((text or "").translate(_TR_FOLD).lower().split())


def _score(query: str, candidate: str) -> float:
    q, c = _fold(query), _fold(candidate)
    if not q or not c or c in _OWN_UI:
        return 0.0
    if q == c:
        return 1.0
    # Cok kisa adaylar (tek kisayol/etiket) yalnizca tam eslesmede sayilir;
    # "1", "2" gibi etiketler cumleye yanlis isaret koymasin.
    if len(c) < 3 or len(q) < 3:
        return 0.0
    if c in q:
        return 0.9
    if q in c:
        return 0.8
    q_tokens = set(q.split())
    c_tokens = set(c.split())
    overlap = len(q_tokens & c_tokens) / max(1, len(q_tokens))
    ratio = difflib.SequenceMatcher(None, q, c).ratio()
    score = overlap * 0.85
    if ratio >= 0.82:  # bulanik eslesme icin yuksek esik: "file"/"fill" gibi yanlislari eler
        score = max(score, ratio)
    return score


def _find_tesseract() -> str | None:
    global _TESS_BINARY
    if _TESS_BINARY is not None:
        return _TESS_BINARY
    candidates: list[str] = []
    found = shutil.which("tesseract") or shutil.which("tesseract.exe")
    if found:
        candidates.append(found)
    candidates += [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    for candidate in candidates:
        if not Path(candidate).is_file():
            continue
        try:
            proc = subprocess.run([candidate, "--version"], capture_output=True,
                                  text=True, errors="replace", timeout=8,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            first = (proc.stdout or "").splitlines()[0] if proc.stdout else ""
            import re

            match = re.search(r"(\d+)\.", first)
            if match and int(match.group(1)) >= 4:
                _TESS_BINARY = candidate
                return candidate
        except Exception:  # noqa: BLE001
            continue
    _TESS_BINARY = ""
    return None


def _tessdata_dir() -> str | None:
    here = Path(__file__).resolve().parent
    candidates = [
        here / "data" / "tessdata",
    ]
    for candidate in candidates:
        if (candidate / "tur.traineddata").is_file():
            return str(candidate)
    return None


def _ocr_lines(png: bytes) -> list[dict]:
    binary = _find_tesseract()
    if not binary:
        return []
    path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
            path = handle.name
            handle.write(png)
        env = os.environ.copy()
        tessdata = _tessdata_dir()
        if tessdata:
            env["TESSDATA_PREFIX"] = tessdata + os.sep
        last = ""
        for lang in ("tur+eng", "eng"):
            try:
                proc = subprocess.run(
                    [binary, path, "stdout", "-l", lang, "--psm", "3", "tsv"],
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=45, env=env,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except Exception as exc:  # noqa: BLE001
                last = str(exc)
                continue
            if proc.returncode == 0 and (proc.stdout or "").strip():
                return _parse_tsv(proc.stdout)
            last = (proc.stderr or "").strip()[:200]
        log.debug("OCR basarisiz: %s", last)
        return []
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def _parse_tsv(tsv: str) -> list[dict]:
    groups: dict[tuple, dict] = {}
    for line in tsv.splitlines():
        parts = line.split("\t")
        if len(parts) < 12 or parts[0].strip() != "5":
            continue
        text = parts[11].strip()
        if not text:
            continue
        try:
            left, top, width, height = int(parts[6]), int(parts[7]), int(parts[8]), int(parts[9])
            conf = float(parts[10])
        except (ValueError, TypeError):
            continue
        if conf < 35:
            continue
        key = (parts[1], parts[2], parts[3], parts[4])
        group = groups.setdefault(key, {"text": [], "x1": left, "y1": top,
                                        "x2": left + width, "y2": top + height})
        group["text"].append(text)
        group["x1"] = min(group["x1"], left)
        group["y1"] = min(group["y1"], top)
        group["x2"] = max(group["x2"], left + width)
        group["y2"] = max(group["y2"], top + height)
    return [{"text": " ".join(data["text"]),
             "x1": data["x1"], "y1": data["y1"],
             "x2": data["x2"], "y2": data["y2"]}
            for data in groups.values()]


def _uia_controls(hwnd: int) -> list[dict]:
    if not hwnd:
        return []
    try:
        import uiautomation as auto
    except ImportError:
        return []
    controls: list[dict] = []
    try:
        with auto.UIAutomationInitializerInThread():
            root = auto.ControlFromHandle(hwnd)
            if root is None:
                return []
            stack = [(root, 0)]
            visited = 0
            while stack and visited < 700:
                control, depth = stack.pop()
                visited += 1
                try:
                    name = (control.Name or "").strip()
                    rect = control.BoundingRectangle
                    left, top = int(rect.left), int(rect.top)
                    right, bottom = int(rect.right), int(rect.bottom)
                    if name and right > left and bottom > top:
                        controls.append({"text": name, "x1": left, "y1": top,
                                         "x2": right, "y2": bottom,
                                         "type": control.ControlTypeName or ""})
                except Exception:  # noqa: BLE001
                    pass
                if depth < 12:
                    try:
                        for child in control.GetChildren():
                            stack.append((child, depth + 1))
                    except Exception:  # noqa: BLE001
                        pass
    except Exception as exc:  # noqa: BLE001
        log.debug("UIA hatasi: %s", exc)
    return controls


def _to_bbox(item: dict, width: int, height: int) -> list[float]:
    x = (item["x1"] + item["x2"]) / 2 / max(1, width) * 1000
    y = (item["y1"] + item["y2"]) / 2 / max(1, height) * 1000
    w = max(1, item["x2"] - item["x1"]) / max(1, width) * 1000
    h = max(1, item["y2"] - item["y1"]) / max(1, height) * 1000
    return [round(max(0, y - h / 2), 1), round(max(0, x - w / 2), 1),
            round(min(1000, y + h / 2), 1), round(min(1000, x + w / 2), 1)]


def detect_shape(png: bytes, bbox: list[float] | None) -> str:
    """Kutunun yuvarlak/pill mi yoksa dikdortgen mi oldugunu tahmin eder."""
    if not bbox:
        return "rect"
    try:
        from PIL import Image

        image = Image.open(io.BytesIO(png)).convert("RGB")
    except Exception:  # noqa: BLE001
        return "rect"
    width, height = image.size
    ymin, xmin, ymax, xmax = bbox
    left = max(0, int(xmin / 1000 * width))
    top = max(0, int(ymin / 1000 * height))
    right = min(width, int(xmax / 1000 * width))
    bottom = min(height, int(ymax / 1000 * height))
    w, h = right - left, bottom - top
    if w < 12 or h < 12:
        return "rect"

    def patch(cx: float, cy: float, size: int = 3) -> tuple[float, ...]:
        box = (max(left, int(cx - size)), max(top, int(cy - size)),
               min(right, int(cx + size)), min(bottom, int(cy + size)))
        crop = image.crop(box)
        if crop.width == 0 or crop.height == 0:
            return (255, 255, 255)
        r, g, b = crop.resize((1, 1), Image.BOX).getpixel((0, 0))
        return (r, g, b)

    def dist(a: tuple[float, ...], b: tuple[float, ...]) -> float:
        return sum(abs(a[i] - b[i]) for i in range(3)) / 3

    inset = max(3, int(min(w, h) * 0.12))
    corners = [
        patch(left + inset, top + inset),
        patch(right - inset, top + inset),
        patch(left + inset, bottom - inset),
        patch(right - inset, bottom - inset),
    ]
    edges = [
        patch(left + w / 2, top + 3),
        patch(left + w / 2, bottom - 3),
        patch(left + 3, top + h / 2),
        patch(right - 3, top + h / 2),
    ]
    corner = tuple(sum(c[i] for c in corners) / 4 for i in range(3))
    edge = tuple(sum(c[i] for c in edges) / 4 for i in range(3))
    center = patch(left + w / 2, top + h / 2)
    rounded = dist(corner, edge) > 17 and dist(corner, center) > 10
    ratio = w / max(1, h)
    if rounded:
        return "circle" if 0.82 <= ratio <= 1.18 else "pill"
    return "rect"


def _window_bounds(hwnd: int) -> tuple[int, int, int, int] | None:
    """Pencere sınırlarını (mutlak piksel) döndürür; alınamazsa None."""
    if not hwnd:
        return None
    try:
        import win32gui

        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        if right > left and bottom > top:
            return (left, top, right, bottom)
    except Exception:  # noqa: BLE001
        return None
    return None


def _inside_window(window: tuple[int, int, int, int],
                   bbox: list[float], width: int, height: int,
                   margin: float = 0.06) -> bool:
    """Kutunun merkezi pencere içinde mi? (hafif pay bırakır)"""
    ymin, xmin, ymax, xmax = bbox
    cx = (xmin + xmax) / 2 / 1000 * width
    cy = (ymin + ymax) / 2 / 1000 * height
    left, top, right, bottom = window
    mx = (right - left) * margin
    my = (bottom - top) * margin
    return (left - mx) <= cx <= (right + mx) and (top - my) <= cy <= (bottom + my)


def refine_steps(png: bytes, steps: list[dict], hwnd: int = 0,
                 origin: tuple[int, int] = (0, 0)) -> list[dict]:
    """Gemini'nin adım kutularını UIA/OCR ile hassaslaştırır.

    origin: yakalanan monitörün sanal masaüstü orijini; UIA mutlak
    koordinatları görüntüye göreli çevirmek için kullanılır.
    """
    try:
        from PIL import Image

        width, height = Image.open(io.BytesIO(png)).size
    except Exception:  # noqa: BLE001
        return steps
    uia_items = _uia_controls(hwnd)
    ox, oy = int(origin[0]), int(origin[1])
    if (ox or oy) and uia_items:
        for item in uia_items:
            item["x1"] -= ox
            item["x2"] -= ox
            item["y1"] -= oy
            item["y2"] -= oy
    ocr_items = _ocr_lines(png)
    window = _window_bounds(hwnd)
    if window is not None:
        window = (window[0] - ox, window[1] - oy,
                  window[2] - ox, window[3] - oy)
    for step in steps or []:
        query = str(step.get("target") or "").strip()
        if not query:
            instruction = str(step.get("instruction") or "")
            query = instruction[:80]
        if not query:
            continue
        best_item = None
        best_score = 0.0
        best_source = ""
        for item in uia_items:
            score = _score(query, item.get("text", ""))
            if score > best_score:
                best_item, best_score, best_source = item, score, "uia"
        for item in ocr_items:
            score = _score(query, item.get("text", ""))
            if score > best_score:
                best_item, best_score, best_source = item, score, "ocr"
        if best_item and best_score >= 0.62:
            step["bbox"] = _to_bbox(best_item, width, height)
            step["refined_by"] = best_source
            step["refined_score"] = round(best_score, 2)
        elif step.get("bbox") and window and not _inside_window(
                window, step["bbox"], width, height):
            # Hedef aktif pencerenin disindayken ve dogrulanamadiysa
            # yanlis cerceve gosterme: metinle yetin.
            step["bbox"] = None
            step["refined_by"] = "clipped"
        step.setdefault("refined_by", "vision")
        if step.get("bbox"):
            step["shape"] = detect_shape(png, step["bbox"])
    return steps
