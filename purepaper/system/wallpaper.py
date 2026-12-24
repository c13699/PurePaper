"""Windows 桌面壁纸设置与填充模式管理."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

if sys.platform == "win32":
    import winreg


SPI_SETDESKWALLPAPER = 0x0014
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02

FIT_MODE_REGISTRY = {
    "fill": ("10", "0"),
    "fit": ("6", "0"),
    "stretch": ("2", "0"),
    "center": ("0", "0"),
    "span": ("22", "0"),
}


def set_wallpaper_fit_mode(fit_mode: str) -> None:
    if sys.platform != "win32":
        return
    style, tile = FIT_MODE_REGISTRY.get(fit_mode, ("10", "0"))
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Control Panel\Desktop",
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(key, "WallpaperStyle", 0, winreg.REG_SZ, style)
            winreg.SetValueEx(key, "TileWallpaper", 0, winreg.REG_SZ, tile)
    except OSError:
        pass


def apply_desktop_wallpaper(image_path: Path | str, fit_mode: str = "fill") -> bool:
    path = Path(image_path).resolve()
    if not path.exists() or not path.is_file():
        return False

    if sys.platform != "win32":
        return True

    set_wallpaper_fit_mode(fit_mode)
    result = ctypes.windll.user32.SystemParametersInfoW(
        SPI_SETDESKWALLPAPER,
        0,
        str(path),
        SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
    )
    return bool(result)
