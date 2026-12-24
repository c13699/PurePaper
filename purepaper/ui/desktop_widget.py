"""桌面壁纸悬浮小挂件：平时极简半透明图标，鼠标移入展开信息卡片（Bing/Google 搜索 + 红心收藏 + 上下切换）."""

from __future__ import annotations

import ctypes
import sys
import webbrowser
from typing import Optional
from urllib.parse import quote_plus

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtGui import QEnterEvent, QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from purepaper.core.scheduler import WallpaperController
from purepaper.models import WallpaperItem

CORNER_LABELS = {
    "top_right": "右上角（推荐）",
    "bottom_right": "右下角",
    "top_left": "左上角",
    "bottom_left": "左下角",
}

SEARCH_ENGINE_LABELS = {
    "bing": "Bing（搜索照片地点与识图）",
    "google": "Google（搜索照片地点与 Lens 识图）",
}


def build_wallpaper_search_url(item: WallpaperItem, search_engine: str = "bing") -> str:
    """优先使用照片真实主体与地点描述构造 Bing/Google 搜索链接（避开 Bing 宽泛节日词链接）."""
    engine = (search_engine or "bing").lower()
    desc = (item.description or "").strip()
    title = (item.title or "").strip()

    # 优先使用照片具体主体与拍摄地描述（如“圣诞集市上的雪花球，萨尔茨堡，奥地利”）
    query = desc or title or "Bing Wallpaper"

    if engine == "google":
        return f"https://www.google.com/search?q={quote_plus(query)}"
    return f"https://www.bing.com/search?q={quote_plus(query)}"


def build_visual_search_url(item: WallpaperItem, search_engine: str = "bing") -> str:
    """使用壁纸公网图片链接跳转到 Bing 识图或 Google Lens 进行以图搜图."""
    engine = (search_engine or "bing").lower()
    img_url = (item.url_fallback or item.url_uhd or "").strip()
    if not img_url:
        return build_wallpaper_search_url(item, search_engine=engine)

    if engine == "google":
        return f"https://lens.google.com/uploadbyurl?url={quote_plus(img_url)}"
    return f"https://www.bing.com/images/search?view=detailv2&iss=sbi&q=imgurl:{quote_plus(img_url)}"


class DesktopWallpaperWidget(QWidget):
    """常驻桌面底层的壁纸悬停小挂件（绝不遮挡正常应用窗口）."""

    COLLAPSE_DELAY_MS = 420
    EDGE_MARGIN = 22
    CARD_WIDTH = 316

    def __init__(self, controller: WallpaperController, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self._current_item: Optional[WallpaperItem] = None
        self._expanded = False
        self._force_quit = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnBottomHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._collapse_timer = QTimer(self)
        self._collapse_timer.setSingleShot(True)
        self._collapse_timer.setInterval(self.COLLAPSE_DELAY_MS)
        self._collapse_timer.timeout.connect(self._collapse)

        # 轻量守护定时器：防止用户按 Win+D 显示桌面后挂件被最小化隐藏
        self._desktop_guard_timer = QTimer(self)
        self._desktop_guard_timer.setInterval(2000)
        self._desktop_guard_timer.timeout.connect(self._ensure_desktop_layer)
        self._desktop_guard_timer.start()

        self._build_ui()
        self._connect_signals()
        self._apply_config_visibility()

        current = self.controller.manager.get_current_wallpaper()
        if current:
            self.update_wallpaper(current)

    def prepare_for_quit(self) -> None:
        self._force_quit = True
        self._desktop_guard_timer.stop()
        self._collapse_timer.stop()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 1. 收起态：极小半透明圆角触发点
        self._pill = QFrame()
        self._pill.setFixedSize(40, 40)
        self._pill.setStyleSheet(
            """
            QFrame {
                background-color: rgba(18, 22, 30, 125);
                border: 1px solid rgba(255, 255, 255, 58);
                border-radius: 20px;
            }
            QFrame:hover {
                background-color: rgba(18, 22, 30, 195);
                border: 1px solid rgba(255, 255, 255, 110);
            }
            """
        )
        pill_layout = QHBoxLayout(self._pill)
        pill_layout.setContentsMargins(0, 0, 0, 0)
        self._pill_icon = QLabel("✦")
        self._pill_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._pill_icon.setStyleSheet(
            "color: rgba(255, 255, 255, 230); font-size: 16px; background: transparent; border: none;"
        )
        pill_layout.addWidget(self._pill_icon)
        outer.addWidget(self._pill)

        # 2. 展开态：半透明深色毛玻璃风壁纸信息卡片
        self._card = QFrame()
        self._card.setFixedWidth(self.CARD_WIDTH)
        self._card.setStyleSheet(
            """
            QFrame#DesktopCard {
                background-color: rgba(18, 22, 30, 222);
                border: 1px solid rgba(255, 255, 255, 48);
                border-radius: 14px;
            }
            QLabel {
                color: #F8FAFC;
                background: transparent;
                border: none;
            }
            QPushButton {
                background-color: rgba(255, 255, 255, 22);
                color: #F8FAFC;
                border: 1px solid rgba(255, 255, 255, 36);
                border-radius: 8px;
                padding: 5px 10px;
                font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 42);
                border-color: rgba(255, 255, 255, 85);
            }
            QPushButton#TitleLink {
                background: transparent;
                border: none;
                text-align: left;
                padding: 0px;
                font-size: 14px;
                font-weight: 700;
                color: #FFFFFF;
            }
            QPushButton#TitleLink:hover {
                color: #7DD3FC;
            }
            QPushButton#HeartBtn {
                font-size: 16px;
                padding: 0px;
                border-radius: 16px;
            }
            QPushButton#HeartBtn[liked="true"] {
                background-color: rgba(244, 63, 94, 215);
                border-color: rgba(251, 113, 133, 240);
                color: #FFFFFF;
            }
            QPushButton#HeartBtn[liked="true"]:hover {
                background-color: rgba(225, 29, 72, 235);
            }
            QPushButton#SearchBtn {
                background-color: rgba(56, 189, 248, 42);
                border-color: rgba(125, 211, 252, 95);
                color: #E0F2FE;
                font-weight: 600;
            }
            QPushButton#SearchBtn:hover {
                background-color: rgba(56, 189, 248, 82);
            }
            """
        )
        self._card.setObjectName("DesktopCard")
        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(14, 12, 14, 12)
        card_layout.setSpacing(8)

        # 顶行：标题（可点击搜索）+ 心形喜欢按钮
        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        self._btn_title = QPushButton("加载壁纸信息中…")
        self._btn_title.setObjectName("TitleLink")
        self._btn_title.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_title.clicked.connect(self._open_search)

        self._btn_heart = QPushButton("♡")
        self._btn_heart.setObjectName("HeartBtn")
        self._btn_heart.setFixedSize(32, 32)
        self._btn_heart.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_heart.setToolTip("喜欢这张壁纸（点击自动下载高清原图到指定目录）")
        self._btn_heart.clicked.connect(lambda: self.controller.toggle_favorite())

        top_row.addWidget(self._btn_title, 1)
        top_row.addWidget(self._btn_heart)
        card_layout.addLayout(top_row)

        # 描述文案
        self._lbl_desc = QLabel("鼠标移开后自动收起")
        self._lbl_desc.setWordWrap(True)
        self._lbl_desc.setStyleSheet(
            "color: rgba(226, 232, 240, 215); font-size: 12px; background: transparent; border: none;"
        )
        card_layout.addWidget(self._lbl_desc)

        # 底部操作行：了解此图（搜照片地点与主体）+ 识图（以图搜图）+ 上一张/下一张
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(6)
        self._btn_search = QPushButton("了解此图")
        self._btn_search.setObjectName("SearchBtn")
        self._btn_search.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_search.setToolTip("搜索这张壁纸的拍摄地点与画面内容")
        self._btn_search.clicked.connect(self._open_search)

        self._btn_visual = QPushButton("识图")
        self._btn_visual.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_visual.setToolTip("以图搜图：直接用这张壁纸在 Bing 识图 / Google Lens 查找来源")
        self._btn_visual.clicked.connect(self._open_visual_search)

        btn_prev = QPushButton("‹")
        btn_prev.setFixedSize(30, 28)
        btn_prev.setToolTip("上一张壁纸")
        btn_prev.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_prev.clicked.connect(lambda: self.controller.previous_wallpaper())

        btn_next = QPushButton("›")
        btn_next.setFixedSize(30, 28)
        btn_next.setToolTip("下一张壁纸")
        btn_next.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_next.clicked.connect(lambda: self.controller.next_wallpaper())

        bottom_row.addWidget(self._btn_search, 1)
        bottom_row.addWidget(self._btn_visual)
        bottom_row.addWidget(btn_prev)
        bottom_row.addWidget(btn_next)
        card_layout.addLayout(bottom_row)

        self._card.hide()
        outer.addWidget(self._card)

    def _connect_signals(self) -> None:
        self.controller.wallpaper_changed.connect(self.update_wallpaper)
        self.controller.config_changed.connect(self._apply_config_visibility)

    def _apply_win32_desktop_layer(self) -> None:
        """在 Windows 上设置 WS_EX_NOACTIVATE 并固定在窗口层级最底层."""
        if sys.platform != "win32":
            return
        try:
            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            GWL_EXSTYLE = -20
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_TOOLWINDOW = 0x00000080
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)

            HWND_BOTTOM = 1
            SWP_NOSIZE = 0x0001
            SWP_NOMOVE = 0x0002
            SWP_NOACTIVATE = 0x0010
            user32.SetWindowPos(
                hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
            )
        except Exception:
            pass

    def _ensure_desktop_layer(self) -> None:
        if self._force_quit or not self.controller.manager.config.desktop_widget_enabled:
            return
        if self.isMinimized():
            self.showNormal()
        if not self.isVisible():
            self.show()
        self._apply_win32_desktop_layer()

    def _apply_config_visibility(self) -> None:
        cfg = self.controller.manager.config
        engine_name = "Google" if cfg.search_engine == "google" else "Bing"
        self._btn_search.setText(f"在 {engine_name} 了解此图")

        if cfg.desktop_widget_enabled:
            if not self.isVisible():
                self.show()
            self._reposition()
            self._apply_win32_desktop_layer()
        else:
            self._collapse_timer.stop()
            self.hide()

    def update_wallpaper(self, item: WallpaperItem) -> None:
        self._current_item = item
        short_title = item.title[:20] + ("…" if len(item.title) > 20 else "")
        self._btn_title.setText(short_title)
        self._btn_title.setToolTip(f"{item.title}（点击搜索详情）")

        desc = item.description or item.copyright_text or "Bing 每日精选高清壁纸"
        if len(desc) > 68:
            desc = desc[:67] + "…"
        self._lbl_desc.setText(desc)

        if item.is_favorite:
            self._btn_heart.setText("♥")
            self._btn_heart.setProperty("liked", True)
            self._btn_heart.setToolTip("已喜欢并保存高清图（点击取消收藏）")
            self._pill_icon.setText("♥")
            self._pill_icon.setStyleSheet(
                "color: #FB7185; font-size: 16px; background: transparent; border: none;"
            )
        else:
            self._btn_heart.setText("♡")
            self._btn_heart.setProperty("liked", False)
            self._btn_heart.setToolTip("喜欢这张壁纸（点击自动下载高清原图到指定目录）")
            self._pill_icon.setText("✦")
            self._pill_icon.setStyleSheet(
                "color: rgba(255, 255, 255, 230); font-size: 16px; background: transparent; border: none;"
            )
        self._btn_heart.style().unpolish(self._btn_heart)
        self._btn_heart.style().polish(self._btn_heart)

        if self._expanded:
            self._reposition()

    def _open_search(self) -> None:
        if not self._current_item:
            return
        url = build_wallpaper_search_url(
            self._current_item,
            search_engine=self.controller.manager.config.search_engine,
        )
        webbrowser.open(url)

    def _open_visual_search(self) -> None:
        if not self._current_item:
            return
        url = build_visual_search_url(
            self._current_item,
            search_engine=self.controller.manager.config.search_engine,
        )
        webbrowser.open(url)

    def _expand(self) -> None:
        self._collapse_timer.stop()
        if self._expanded:
            return
        self._expanded = True
        self._pill.hide()
        self._card.show()
        self._reposition()
        self._apply_win32_desktop_layer()

    def _collapse(self) -> None:
        if not self._expanded:
            return
        self._expanded = False
        self._card.hide()
        self._pill.show()
        self._reposition()
        self._apply_win32_desktop_layer()

    def _reposition(self) -> None:
        self.adjustSize()
        screen = QGuiApplication.primaryScreen()
        if not screen:
            return
        avail = screen.availableGeometry()
        corner = self.controller.manager.config.desktop_widget_corner or "top_right"
        w, h = self.width(), self.height()
        m = self.EDGE_MARGIN

        if corner == "top_left":
            x = avail.left() + m
            y = avail.top() + m
        elif corner == "bottom_left":
            x = avail.left() + m
            y = avail.bottom() - h - m
        elif corner == "bottom_right":
            x = avail.right() - w - m
            y = avail.bottom() - h - m
        else:  # top_right
            x = avail.right() - w - m
            y = avail.top() + m

        self.move(x, y)

    def enterEvent(self, event: QEnterEvent) -> None:
        self._expand()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._collapse_timer.start()
        super().leaveEvent(event)
