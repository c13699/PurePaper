"""现代 Windows 11 Fluent 风格样式表（支持自动跟随系统浅色/深色主题）."""

from __future__ import annotations

import sys

if sys.platform == "win32":
    import winreg


def is_windows_dark_mode() -> bool:
    if sys.platform != "win32":
        return False
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return int(val) == 0
    except OSError:
        return False


def resolve_dark_mode(theme_setting: str) -> bool:
    if theme_setting == "dark":
        return True
    if theme_setting == "light":
        return False
    return is_windows_dark_mode()


def build_stylesheet(dark: bool) -> str:
    if dark:
        bg = "#1C1E22"
        sidebar_bg = "#16181C"
        card_bg = "#24272D"
        card_hover = "#2C3038"
        border = "#333842"
        text = "#F3F4F6"
        muted = "#9CA3AF"
        accent = "#38BDF8"
        accent_hover = "#7DD3FC"
        accent_text = "#0B1220"
        input_bg = "#1C1F24"
    else:
        bg = "#F5F7FA"
        sidebar_bg = "#EEF2F7"
        card_bg = "#FFFFFF"
        card_hover = "#F8FAFC"
        border = "#E2E8F0"
        text = "#111827"
        muted = "#64748B"
        accent = "#0067C0"
        accent_hover = "#1975C5"
        accent_text = "#FFFFFF"
        input_bg = "#FFFFFF"

    return f"""
    QDialog, QWidget {{
        background-color: {bg};
        color: {text};
        font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
        font-size: 13px;
    }}
    QFrame#Card {{
        background-color: {card_bg};
        border: 1px solid {border};
        border-radius: 12px;
    }}
    QLabel#PageTitle {{
        font-size: 18px;
        font-weight: 700;
        background: transparent;
    }}
    QLabel#MutedText {{
        color: {muted};
        background: transparent;
    }}
    QLabel#Badge {{
        background-color: {sidebar_bg};
        color: {accent};
        border: 1px solid {border};
        border-radius: 6px;
        padding: 3px 8px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton {{
        background-color: {card_bg};
        color: {text};
        border: 1px solid {border};
        border-radius: 8px;
        padding: 6px 13px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {card_hover};
        border-color: {accent};
    }}
    QPushButton[primary="true"] {{
        background-color: {accent};
        color: {accent_text};
        border: none;
        font-weight: 600;
    }}
    QPushButton[primary="true"]:hover {{
        background-color: {accent_hover};
    }}
    QLineEdit, QComboBox, QSpinBox {{
        background-color: {input_bg};
        color: {text};
        border: 1px solid {border};
        border-radius: 6px;
        padding: 5px 10px;
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border-color: {accent};
    }}
    QCheckBox {{
        spacing: 8px;
        background: transparent;
    }}
    """
