"""Windows 当前用户级开机自启动管理（无需管理员权限）."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from purepaper import APP_NAME

if sys.platform == "win32":
    import winreg

RUN_REGISTRY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"


def build_autostart_command(
    silent: bool = True,
    executable: Optional[str] = None,
    script_path: Optional[Path] = None,
    is_frozen: Optional[bool] = None,
) -> str:
    frozen = getattr(sys, "frozen", False) if is_frozen is None else is_frozen
    exe = executable or sys.executable

    if frozen:
        cmd = f'"{exe}"'
    else:
        exe_path = Path(exe)
        if exe_path.name.lower() == "python.exe":
            pythonw = exe_path.with_name("pythonw.exe")
            if pythonw.exists():
                exe = str(pythonw)
        entry = script_path or (Path(__file__).resolve().parents[2] / "main.py")
        cmd = f'"{exe}" "{entry}"'

    if silent:
        cmd += " --silent"
    return cmd


def is_autostart_enabled(app_name: str = APP_NAME) -> bool:
    if sys.platform != "win32":
        return False
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_REGISTRY_PATH, 0, winreg.KEY_READ
        ) as key:
            val, _ = winreg.QueryValueEx(key, app_name)
            return bool(val)
    except FileNotFoundError:
        return False
    except OSError:
        return False


def set_autostart(
    enabled: bool,
    silent: bool = True,
    app_name: str = APP_NAME,
) -> bool:
    if sys.platform != "win32":
        return True
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_REGISTRY_PATH,
            0,
            winreg.KEY_SET_VALUE | winreg.KEY_READ,
        ) as key:
            if enabled:
                cmd = build_autostart_command(silent=silent)
                winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, app_name)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
