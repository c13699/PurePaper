"""Windows 右下角系统托盘图标与精简右键菜单."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from purepaper import APP_DISPLAY_NAME
from purepaper.core.scheduler import WallpaperController
from purepaper.models import WallpaperItem


def open_folder_in_explorer(folder: Path | str) -> None:
    path = Path(folder)
    path.mkdir(parents=True, exist_ok=True)
    if hasattr(os, "startfile"):
        os.startfile(str(path))  # type: ignore[attr-defined]


class PurePaperTray(QSystemTrayIcon):
    """常驻右下角托盘，提供极简无打扰的壁纸控制菜单."""

    open_settings_requested = Signal()
    quit_requested = Signal()

    def __init__(
        self,
        icon: QIcon,
        controller: WallpaperController,
        parent=None,
    ) -> None:
        super().__init__(icon, parent)
        self.controller = controller
        self._current_item: Optional[WallpaperItem] = None
        self.setToolTip(APP_DISPLAY_NAME)

        self._menu = QMenu()

        self._act_title = QAction("当前：准备中…", self._menu)
        self._act_title.setEnabled(False)

        self._act_next = QAction("下一张", self._menu)
        self._act_next.triggered.connect(lambda: self.controller.next_wallpaper())

        self._act_prev = QAction("上一张", self._menu)
        self._act_prev.triggered.connect(lambda: self.controller.previous_wallpaper())

        self._act_fav = QAction("♡ 喜欢并下载高清图", self._menu)
        self._act_fav.setCheckable(True)
        self._act_fav.triggered.connect(lambda: self.controller.toggle_favorite())

        self._act_autostart = QAction("开机自启动", self._menu)
        self._act_autostart.setCheckable(True)
        self._act_autostart.triggered.connect(self._on_autostart_toggled)

        self._act_open_fav_dir = QAction("打开喜欢文件夹", self._menu)
        self._act_open_fav_dir.triggered.connect(self._open_favorites_dir)

        self._act_settings = QAction("设置…", self._menu)
        self._act_settings.triggered.connect(self.open_settings_requested.emit)

        self._act_quit = QAction("退出", self._menu)
        self._act_quit.triggered.connect(self.quit_requested.emit)

        self._menu.addAction(self._act_title)
        self._menu.addSeparator()
        self._menu.addAction(self._act_next)
        self._menu.addAction(self._act_prev)
        self._menu.addAction(self._act_fav)
        self._menu.addSeparator()
        self._menu.addAction(self._act_autostart)
        self._menu.addAction(self._act_open_fav_dir)
        self._menu.addAction(self._act_settings)
        self._menu.addSeparator()
        self._menu.addAction(self._act_quit)

        self.setContextMenu(self._menu)
        self.activated.connect(self._on_activated)

        self.controller.wallpaper_changed.connect(self.update_wallpaper_state)
        self.controller.config_changed.connect(self.sync_config_state)
        self.controller.favorite_saved.connect(self._on_favorite_saved)
        self.sync_config_state()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.open_settings_requested.emit()

    def _on_autostart_toggled(self, checked: bool) -> None:
        self.controller.set_autostart(checked)

    def _open_favorites_dir(self) -> None:
        open_folder_in_explorer(self.controller.manager.config.favorites_dir)

    def update_wallpaper_state(self, item: WallpaperItem) -> None:
        self._current_item = item
        short_title = item.title[:22] + ("…" if len(item.title) > 22 else "")
        self._act_title.setText(f"当前：{short_title}")

        self._act_fav.blockSignals(True)
        self._act_fav.setChecked(item.is_favorite)
        self._act_fav.setText("♥ 已喜欢（点击取消）" if item.is_favorite else "♡ 喜欢并下载高清图")
        self._act_fav.blockSignals(False)

        res = f" ({item.width}×{item.height})" if item.width and item.height else ""
        self.setToolTip(f"{APP_DISPLAY_NAME}\n{item.title}{res}")

    def sync_config_state(self) -> None:
        autostart = self.controller.manager.config.autostart
        self._act_autostart.blockSignals(True)
        self._act_autostart.setChecked(autostart)
        self._act_autostart.blockSignals(False)

    def _on_favorite_saved(self, item: WallpaperItem, saved_path: str) -> None:
        if self.controller.manager.config.notify_on_favorite_download:
            self.showMessage(
                "已下载高清壁纸",
                f"《{item.title}》已保存至：\n{saved_path}",
                QSystemTrayIcon.MessageIcon.Information,
                3500,
            )
