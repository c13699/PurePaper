"""PurePaper 轻量设置窗口（无主面板，仅在点击托盘或右键“设置”时弹出）."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from purepaper import APP_DISPLAY_NAME, APP_VERSION
from purepaper.core.manager import MAX_CACHE_IMAGES
from purepaper.core.scheduler import WallpaperController
from purepaper.providers.bing import BING_MARKETS
from purepaper.ui.desktop_widget import CORNER_LABELS, SEARCH_ENGINE_LABELS
from purepaper.ui.tray import open_folder_in_explorer


class SettingsDialog(QDialog):
    """紧凑优雅的设置窗口；关闭仅隐藏，不影响托盘后台运行."""

    theme_changed = Signal(str)

    def __init__(self, controller: WallpaperController, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self._force_quit = False

        self.setWindowTitle(f"{APP_DISPLAY_NAME} 设置 (v{APP_VERSION})")
        self.setFixedWidth(560)
        self._build_ui()
        self._load_from_config()

        self.controller.config_changed.connect(self._load_from_config)

    def prepare_for_quit(self) -> None:
        self._force_quit = True

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._force_quit:
            event.accept()
            return
        self.hide()
        event.ignore()

    def show_and_activate(self) -> None:
        self._load_from_config()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("PurePaper 设置")
        title.setObjectName("PageTitle")
        display = self.controller.manager.get_display_info()
        badge = QLabel(f"当前屏幕 {display.label}")
        badge.setObjectName("Badge")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(badge)
        root.addLayout(header)

        # 卡片 1：喜欢壁纸下载
        card_fav = QFrame()
        card_fav.setObjectName("Card")
        fav_form = QFormLayout(card_fav)
        fav_form.setContentsMargins(14, 12, 14, 12)
        fav_form.setSpacing(10)

        dir_row = QHBoxLayout()
        self._edit_fav_dir = QLineEdit()
        self._edit_fav_dir.setReadOnly(True)
        btn_browse = QPushButton("选择目录…")
        btn_browse.clicked.connect(self._choose_favorites_dir)
        btn_open = QPushButton("打开")
        btn_open.clicked.connect(
            lambda: open_folder_in_explorer(
                self._edit_fav_dir.text() or self.controller.manager.config.favorites_dir
            )
        )
        dir_row.addWidget(self._edit_fav_dir, 1)
        dir_row.addWidget(btn_browse)
        dir_row.addWidget(btn_open)
        fav_form.addRow("喜欢保存路径：", dir_row)

        self._combo_save_mode = QComboBox()
        self._combo_save_mode.addItem("保存 >= 当前物理分辨率的最高清原图（推荐）", "original")
        self._combo_save_mode.addItem("按当前屏幕物理分辨率居中精准裁剪", "crop_to_screen")
        fav_form.addRow("下载清晰度：", self._combo_save_mode)

        self._chk_notify = QCheckBox("标记“喜欢”下载完成后显示托盘提示")
        fav_form.addRow("", self._chk_notify)
        root.addWidget(card_fav)

        # 卡片 2：桌面悬停小挂件、切换、缓存与开机自启
        card_sys = QFrame()
        card_sys.setObjectName("Card")
        sys_form = QFormLayout(card_sys)
        sys_form.setContentsMargins(14, 12, 14, 12)
        sys_form.setSpacing(10)

        self._chk_autostart = QCheckBox("开机自动启动（静默驻留右下角托盘，无需管理员权限）")
        sys_form.addRow("自启动：", self._chk_autostart)

        self._chk_desktop_widget = QCheckBox("启用桌面悬停小挂件（桌面底层不遮挡软件，鼠标移入展开）")
        sys_form.addRow("桌面挂件：", self._chk_desktop_widget)

        widget_row = QHBoxLayout()
        self._combo_corner = QComboBox()
        for code, label in CORNER_LABELS.items():
            self._combo_corner.addItem(label, code)
        self._combo_search = QComboBox()
        for code, label in SEARCH_ENGINE_LABELS.items():
            self._combo_search.addItem(label, code)
        widget_row.addWidget(self._combo_corner)
        widget_row.addWidget(self._combo_search, 1)
        sys_form.addRow("位置与搜索：", widget_row)

        self._combo_market = QComboBox()
        for code, name in BING_MARKETS.items():
            self._combo_market.addItem(name, code)
        sys_form.addRow("Bing 地区：", self._combo_market)

        sched_row = QHBoxLayout()
        self._combo_schedule = QComboBox()
        self._combo_schedule.addItem("每日自动更新", "daily")
        self._combo_schedule.addItem("每隔固定小时切换", "interval")
        self._combo_schedule.addItem("仅手动切换", "manual")
        self._combo_schedule.currentIndexChanged.connect(self._update_interval_state)

        self._combo_interval = QComboBox()
        for hrs in (1, 3, 6, 12, 24):
            self._combo_interval.addItem(f"每 {hrs} 小时", hrs)
        sched_row.addWidget(self._combo_schedule, 1)
        sched_row.addWidget(self._combo_interval)
        sys_form.addRow("切换频率：", sched_row)

        self._chk_fav_only = QCheckBox("仅从“我的喜欢”本地收藏中轮播")
        sys_form.addRow("", self._chk_fav_only)

        self._combo_fit = QComboBox()
        self._combo_fit.addItem("填充（推荐）", "fill")
        self._combo_fit.addItem("适应", "fit")
        self._combo_fit.addItem("拉伸", "stretch")
        self._combo_fit.addItem("居中", "center")
        self._combo_fit.addItem("跨屏", "span")
        sys_form.addRow("壁纸填充：", self._combo_fit)

        cache_row = QHBoxLayout()
        self._spin_cache = QSpinBox()
        self._spin_cache.setRange(1, MAX_CACHE_IMAGES)
        self._spin_cache.setSuffix(" 张（最多 7 张）")
        self._lbl_cache = QLabel("")
        self._lbl_cache.setObjectName("MutedText")
        btn_clear = QPushButton("清理缓存")
        btn_clear.setToolTip("仅清理临时缓存，绝不删除已喜欢的壁纸")
        btn_clear.clicked.connect(self._on_clear_cache)
        cache_row.addWidget(self._spin_cache)
        cache_row.addWidget(self._lbl_cache, 1)
        cache_row.addWidget(btn_clear)
        sys_form.addRow("本地缓存：", cache_row)

        self._combo_theme = QComboBox()
        self._combo_theme.addItem("跟随系统", "system")
        self._combo_theme.addItem("浅色", "light")
        self._combo_theme.addItem("深色", "dark")
        sys_form.addRow("设置窗主题：", self._combo_theme)

        self._edit_proxy = QLineEdit()
        self._edit_proxy.setPlaceholderText("留空默认自动跟随系统代理")
        sys_form.addRow("网络代理：", self._edit_proxy)
        root.addWidget(card_sys)

        footer = QHBoxLayout()
        note = QLabel("零广告 · 纯净本地运行")
        note.setObjectName("MutedText")
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.hide)
        btn_save = QPushButton("保存设置")
        btn_save.setProperty("primary", True)
        btn_save.clicked.connect(self._save_and_close)
        footer.addWidget(note)
        footer.addStretch(1)
        footer.addWidget(btn_cancel)
        footer.addWidget(btn_save)
        root.addLayout(footer)

    @staticmethod
    def _select_combo(combo: QComboBox, value) -> None:
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _update_interval_state(self) -> None:
        self._combo_interval.setEnabled(self._combo_schedule.currentData() == "interval")

    def _refresh_cache_label(self) -> None:
        count, mb = self.controller.manager.get_cache_stats()
        self._lbl_cache.setText(f"当前 {count} 张 ({mb:.1f} MB)")

    def _load_from_config(self) -> None:
        cfg = self.controller.manager.config
        self._edit_fav_dir.setText(cfg.favorites_dir)
        self._select_combo(self._combo_save_mode, cfg.save_resolution_mode)
        self._chk_notify.setChecked(cfg.notify_on_favorite_download)
        self._chk_autostart.setChecked(cfg.autostart)
        self._chk_desktop_widget.setChecked(cfg.desktop_widget_enabled)
        self._select_combo(self._combo_corner, cfg.desktop_widget_corner)
        self._select_combo(self._combo_search, cfg.search_engine)
        self._select_combo(self._combo_market, cfg.bing_market)
        self._select_combo(self._combo_schedule, cfg.schedule_mode)
        self._select_combo(self._combo_interval, cfg.interval_hours)
        self._chk_fav_only.setChecked(cfg.favorites_only_rotation)
        self._select_combo(self._combo_fit, cfg.fit_mode)
        self._spin_cache.setValue(min(MAX_CACHE_IMAGES, max(1, cfg.cache_max_items)))
        self._select_combo(self._combo_theme, cfg.theme)
        self._edit_proxy.setText(cfg.proxy_url)
        self._update_interval_state()
        self._refresh_cache_label()

    def _choose_favorites_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            "选择喜欢壁纸的保存目录",
            self._edit_fav_dir.text() or str(Path.home()),
        )
        if chosen:
            self._edit_fav_dir.setText(chosen)

    def _on_clear_cache(self) -> None:
        self.controller.manager.clear_cache_now()
        self._refresh_cache_label()

    def _save_and_close(self) -> None:
        cfg = self.controller.manager.config
        old_fit = cfg.fit_mode
        old_theme = cfg.theme
        old_market = cfg.bing_market

        if self._edit_fav_dir.text().strip():
            cfg.favorites_dir = self._edit_fav_dir.text().strip()
        cfg.save_resolution_mode = self._combo_save_mode.currentData()
        cfg.notify_on_favorite_download = self._chk_notify.isChecked()
        cfg.autostart = self._chk_autostart.isChecked()
        cfg.silent_on_autostart = True
        cfg.desktop_widget_enabled = self._chk_desktop_widget.isChecked()
        cfg.desktop_widget_corner = self._combo_corner.currentData()
        cfg.search_engine = self._combo_search.currentData()
        cfg.bing_market = self._combo_market.currentData()
        cfg.schedule_mode = self._combo_schedule.currentData()
        cfg.interval_hours = int(self._combo_interval.currentData())
        cfg.favorites_only_rotation = self._chk_fav_only.isChecked()
        cfg.fit_mode = self._combo_fit.currentData()
        cfg.cache_max_items = int(self._spin_cache.value())
        cfg.theme = self._combo_theme.currentData()
        cfg.proxy_url = self._edit_proxy.text().strip()

        self.controller.manager.save_config()
        ok = self.controller.manager.sync_autostart_setting()
        self.controller.config_changed.emit()

        if cfg.theme != old_theme:
            self.theme_changed.emit(cfg.theme)
        if cfg.fit_mode != old_fit:
            self.controller.reapply_current_fit_mode()
        if cfg.bing_market != old_market:
            self.controller.refresh_today()

        if not ok:
            QMessageBox.warning(self, "提示", "设置已保存，但写入开机自启动注册表项时失败。")
            return
        self.hide()
