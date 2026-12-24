"""PurePaper 数据模型定义."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional


@dataclass
class DisplayInfo:
    """主显示器真实物理分辨率信息."""

    width: int
    height: int
    scale_factor: float = 1.0

    @property
    def label(self) -> str:
        return f"{self.width}×{self.height}"

    @property
    def filename_tag(self) -> str:
        return f"{self.width}x{self.height}"


@dataclass
class WallpaperItem:
    """统一壁纸数据结构（与壁纸源解耦）."""

    id: str
    source: str
    date: str  # YYYY-MM-DD
    title: str
    description: str = ""
    copyright_text: str = ""
    copyright_link: str = ""
    url_uhd: str = ""
    url_fallback: str = ""
    resolution_urls: Dict[str, str] = field(default_factory=dict)
    width: int = 0
    height: int = 0
    cache_path: str = ""
    thumb_path: str = ""
    is_favorite: bool = False
    favorite_path: str = ""
    is_blacklisted: bool = False
    last_shown_at: str = ""
    created_at: str = ""

    def best_download_urls(self, target_width: int, target_height: int) -> List[str]:
        """按目标物理分辨率返回从高到低的候选下载 URL 列表."""
        candidates: List[str] = []

        if self.url_uhd:
            candidates.append(self.url_uhd)

        parsed: List[tuple[int, int, str]] = []
        for res_key, url in self.resolution_urls.items():
            if not url:
                continue
            if "x" in res_key.lower():
                parts = res_key.lower().split("x")
                try:
                    w, h = int(parts[0]), int(parts[1])
                    parsed.append((w, h, url))
                except ValueError:
                    pass
        parsed.sort(
            key=lambda item: (item[0] >= target_width and item[1] >= target_height, item[0] * item[1]),
            reverse=True,
        )
        for _, _, url in parsed:
            if url not in candidates:
                candidates.append(url)

        if self.url_fallback and self.url_fallback not in candidates:
            candidates.append(self.url_fallback)

        return candidates


@dataclass
class AppConfig:
    """用户持久化配置."""

    # 开机与启动
    autostart: bool = True
    silent_on_autostart: bool = True
    notify_on_favorite_download: bool = True

    # 喜欢下载设置
    favorites_dir: str = ""
    save_resolution_mode: str = "original"  # "original" | "crop_to_screen"

    # 壁纸源设置
    provider: str = "bing"
    bing_market: str = "zh-CN"

    # 桌面展示与轮播
    fit_mode: str = "fill"  # "fill" | "fit" | "stretch" | "center" | "span"
    schedule_mode: str = "daily"  # "daily" | "interval" | "manual"
    interval_hours: int = 3
    favorites_only_rotation: bool = False
    rotation_paused: bool = False

    # 网络与缓存（默认最多 7 张本地预缓存）
    proxy_url: str = ""
    cache_max_items: int = 7
    cache_max_mb: int = 120

    # 外观: "system" | "light" | "dark"
    theme: str = "system"

    # 桌面壁纸悬浮小挂件（类似 Bing 壁纸 / Windows 聚焦右上角悬停提示）
    desktop_widget_enabled: bool = True
    desktop_widget_corner: str = "top_right"  # "top_right" | "bottom_right" | "top_left" | "bottom_left"
    search_engine: str = "bing"  # "bing" | "google"

    # 状态记录
    current_wallpaper_id: str = ""
    last_rotation_at: str = ""
    last_daily_date: str = ""

    def to_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Optional[Dict]) -> "AppConfig":
        if not isinstance(data, dict):
            return cls()
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)
