"""Windows entegrasyonu: ön plan penceresi, aktif monitör ve ekran görüntüsü."""
from __future__ import annotations

import logging

import psutil
import win32api
import win32gui
import win32process

log = logging.getLogger("nimastro.automation")


def foreground_info() -> dict:
    try:
        hwnd = win32gui.GetForegroundWindow()
        title = win32gui.GetWindowText(hwnd) or ""
        _thread, pid = win32process.GetWindowThreadProcessId(hwnd)
        process = ""
        try:
            process = psutil.Process(pid).name()
        except Exception:  # noqa: BLE001
            pass
        return {"hwnd": hwnd, "title": title, "pid": pid, "process": process}
    except Exception:  # noqa: BLE001
        return {"hwnd": 0, "title": "", "pid": 0, "process": ""}


def _window_center(hwnd: int) -> tuple[int, int] | None:
    """Pencerenin (görünür sınırlar dahil) merkezini döndürür."""
    if not hwnd:
        return None
    try:
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        if right > left and bottom > top:
            return (left + right) // 2, (top + bottom) // 2
    except Exception:  # noqa: BLE001
        pass
    return None


def active_monitor(hwnd: int = 0) -> dict:
    """Verilen (veya ön plandaki) pencereyi içeren monitörün fiziksel bilgisi.

    {"left","top","width","height","device"} — sol/üst koordinatlar Windows
    sanal masaüstü mutlak pikselleridir; birincil monitör her zaman (0,0).
    """
    center = _window_center(hwnd)
    if center is None:
        try:
            center = win32api.GetCursorPos()
        except Exception:  # noqa: BLE001
            center = None
    try:
        monitors = []
        for handle, _hdc, _rect in win32api.EnumDisplayMonitors():
            info = win32api.GetMonitorInfo(handle)
            rect = tuple(info.get("Monitor") or ())
            if len(rect) == 4:
                monitors.append((rect, str(info.get("Device") or "")))
        if monitors:
            if center is not None:
                cx, cy = center
                for rect, device in monitors:
                    if rect[0] <= cx < rect[2] and rect[1] <= cy < rect[3]:
                        left, top, right, bottom = rect
                        return {"left": left, "top": top,
                                "width": right - left, "height": bottom - top,
                                "device": device}
            rect, device = monitors[0]
            left, top, right, bottom = rect
            return {"left": left, "top": top,
                    "width": right - left, "height": bottom - top,
                    "device": device}
    except Exception as exc:  # noqa: BLE001
        log.debug("Monitor bilgisi alinamadi: %s", exc)
    # Yedek: birincil monitör (sanal koordinatlarda daima 0,0).
    return {"left": 0, "top": 0,
            "width": win32api.GetSystemMetrics(0),
            "height": win32api.GetSystemMetrics(1),
            "device": ""}


def capture_monitor(monitor: dict | None = None) -> bytes:
    """İstenen monitörü (varsayılan: aktif) PNG olarak yakalar."""
    import mss
    import mss.tools

    target = monitor or active_monitor()
    spec = {"left": int(target["left"]), "top": int(target["top"]),
            "width": int(target["width"]), "height": int(target["height"])}
    with mss.mss() as sct:
        shot = sct.grab(spec)
        return mss.tools.to_png(shot.rgb, shot.size)
