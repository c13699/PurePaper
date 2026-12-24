"""真实物理屏幕分辨率检测（规避 Windows 高 DPI 缩放偏差）."""

from __future__ import annotations

import ctypes
import sys

from purepaper.models import DisplayInfo


def enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def get_primary_display_info() -> DisplayInfo:
    if sys.platform == "win32":
        enable_dpi_awareness()
        try:
            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32
            width = int(user32.GetSystemMetrics(0))
            height = int(user32.GetSystemMetrics(1))

            hdc = user32.GetDC(0)
            try:
                phys_w = int(gdi32.GetDeviceCaps(hdc, 118))
                phys_h = int(gdi32.GetDeviceCaps(hdc, 117))
                dpi_x = int(gdi32.GetDeviceCaps(hdc, 88))
            finally:
                user32.ReleaseDC(0, hdc)

            final_w = max(width, phys_w)
            final_h = max(height, phys_h)
            scale = round(dpi_x / 96.0, 2) if dpi_x > 0 else 1.0
            if final_w > 0 and final_h > 0:
                return DisplayInfo(width=final_w, height=final_h, scale_factor=scale)
        except Exception:
            pass

    return DisplayInfo(width=1920, height=1080, scale_factor=1.0)
