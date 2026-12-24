"""PurePaper（纯净壁纸）程序入口 — 纯右下角托盘 + 桌面悬停小挂件 + 轻量设置弹窗."""

from __future__ import annotations

import argparse
import sys

from PySide6.QtCore import Qt
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from purepaper import APP_NAME
from purepaper.core.manager import WallpaperManager
from purepaper.core.scheduler import WallpaperController
from purepaper.system.display import enable_dpi_awareness
from purepaper.ui.desktop_widget import DesktopWallpaperWidget
from purepaper.ui.icons import create_app_icon
from purepaper.ui.settings_dialog import SettingsDialog
from purepaper.ui.theme import build_stylesheet, resolve_dark_mode
from purepaper.ui.tray import PurePaperTray

SINGLE_INSTANCE_SERVER_NAME = f"{APP_NAME}_SingleInstance_v1"


def _notify_existing_instance() -> bool:
    socket = QLocalSocket()
    socket.connectToServer(SINGLE_INSTANCE_SERVER_NAME)
    if socket.waitForConnected(250):
        socket.write(b"SETTINGS")
        socket.flush()
        socket.waitForBytesWritten(250)
        socket.disconnectFromServer()
        return True
    return False


def _start_instance_server(on_settings_requested) -> QLocalServer:
    QLocalServer.removeServer(SINGLE_INSTANCE_SERVER_NAME)
    server = QLocalServer()

    def _on_new_connection() -> None:
        conn = server.nextPendingConnection()
        if not conn:
            return
        if conn.waitForReadyRead(200):
            data = bytes(conn.readAll())
            if b"SETTINGS" in data:
                on_settings_requested()
        conn.disconnectFromServer()
        conn.deleteLater()

    server.newConnection.connect(_on_new_connection)
    server.listen(SINGLE_INSTANCE_SERVER_NAME)
    return server


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="PurePaper 纯净每日高清壁纸")
    parser.add_argument(
        "--silent",
        action="store_true",
        help="开机静默启动参数",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)

    enable_dpi_awareness()
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)

    if _notify_existing_instance():
        return 0

    icon = create_app_icon()
    app.setWindowIcon(icon)

    manager = WallpaperManager()
    manager.sync_autostart_setting()

    def _apply_theme(theme_name: str) -> None:
        dark = resolve_dark_mode(theme_name)
        app.setStyleSheet(build_stylesheet(dark))

    _apply_theme(manager.config.theme)

    controller = WallpaperController(manager)
    settings_dialog = SettingsDialog(controller)
    settings_dialog.theme_changed.connect(_apply_theme)

    desktop_widget = DesktopWallpaperWidget(controller)

    tray = PurePaperTray(icon, controller)
    tray.open_settings_requested.connect(settings_dialog.show_and_activate)

    def _quit_app() -> None:
        desktop_widget.prepare_for_quit()
        desktop_widget.close()
        settings_dialog.prepare_for_quit()
        settings_dialog.close()
        tray.hide()
        app.quit()

    tray.quit_requested.connect(_quit_app)
    tray.show()

    _server = _start_instance_server(settings_dialog.show_and_activate)  # noqa: F841

    controller.startup_check(silent=True if args.silent else True)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
