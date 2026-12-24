"""核心壁纸管理器：拉取、7 张本地预缓存秒切、上一张/下一张、喜欢自动下载与开机自启."""

from __future__ import annotations

import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from purepaper.config import (
    ConfigManager,
    get_app_data_dir,
    get_cache_dir,
    get_db_path,
    get_thumbs_dir,
)
from purepaper.core.downloader import (
    build_cache_filename,
    download_best_image,
    export_favorite_wallpaper,
    inspect_image_size,
)
from purepaper.database import WallpaperDatabase
from purepaper.models import AppConfig, DisplayInfo, WallpaperItem
from purepaper.providers.base import WallpaperProvider
from purepaper.providers.bing import BingWallpaperProvider
from purepaper.system.autostart import is_autostart_enabled, set_autostart
from purepaper.system.display import get_primary_display_info
from purepaper.system.wallpaper import apply_desktop_wallpaper

MAX_CACHE_IMAGES = 7


class WallpaperManager:
    def __init__(
        self,
        base_dir: Optional[Path] = None,
        provider: Optional[WallpaperProvider] = None,
        display_info: Optional[DisplayInfo] = None,
    ) -> None:
        self.base_dir = Path(base_dir) if base_dir else get_app_data_dir()
        self.cache_dir = get_cache_dir(self.base_dir)
        self.thumbs_dir = get_thumbs_dir(self.base_dir)
        self.config_manager = ConfigManager(self.base_dir / "config.json")
        if self.config_manager.config.cache_max_items > MAX_CACHE_IMAGES or self.config_manager.config.cache_max_items < 1:
            self.config_manager.config.cache_max_items = MAX_CACHE_IMAGES
            self.config_manager.save()

        self.db = WallpaperDatabase(get_db_path(self.base_dir))
        self._custom_provider = provider
        self._fixed_display_info = display_info
        self._download_lock = threading.Lock()
        self._session_history: List[str] = []

        recent = self.db.list_history(limit=20)
        self._session_history = [item.id for item in reversed(recent)]

    @property
    def config(self) -> AppConfig:
        return self.config_manager.config

    @property
    def cache_limit(self) -> int:
        return max(1, min(MAX_CACHE_IMAGES, int(self.config.cache_max_items or MAX_CACHE_IMAGES)))

    def save_config(self) -> None:
        self.config.cache_max_items = self.cache_limit
        self.config_manager.save()

    def get_display_info(self) -> DisplayInfo:
        if self._fixed_display_info is not None:
            return self._fixed_display_info
        return get_primary_display_info()

    def get_proxies(self) -> Optional[Dict[str, str]]:
        proxy = (self.config.proxy_url or "").strip()
        if not proxy:
            return None
        return {"http": proxy, "https": proxy}

    def get_provider(self) -> WallpaperProvider:
        if self._custom_provider is not None:
            return self._custom_provider
        return BingWallpaperProvider(market=self.config.bing_market)

    def sync_provider(self, count: int = MAX_CACHE_IMAGES) -> List[WallpaperItem]:
        provider = self.get_provider()
        items = provider.fetch_wallpapers(count=count, proxies=self.get_proxies())
        stored: List[WallpaperItem] = []
        for item in items:
            stored.append(self.db.upsert_wallpaper(item))
        return stored

    @staticmethod
    def _has_local_file(item: WallpaperItem) -> Optional[Path]:
        for raw in (item.favorite_path, item.cache_path):
            if raw:
                p = Path(raw)
                if p.exists() and p.is_file() and p.stat().st_size > 0:
                    return p
        return None

    def ensure_local_image(self, item: WallpaperItem) -> Tuple[Path, int, int]:
        existing = self._has_local_file(item)
        if existing is not None:
            if item.width > 0 and item.height > 0:
                return existing, item.width, item.height
            try:
                w, h = inspect_image_size(existing)
                return existing, w, h
            except Exception:
                if item.cache_path and Path(item.cache_path).resolve() == existing.resolve():
                    existing.unlink(missing_ok=True)

        with self._download_lock:
            refreshed = self.db.get_wallpaper(item.id) or item
            existing = self._has_local_file(refreshed)
            if existing is not None:
                w, h = (
                    (refreshed.width, refreshed.height)
                    if refreshed.width > 0 and refreshed.height > 0
                    else inspect_image_size(existing)
                )
                return existing, w, h

            display = self.get_display_info()
            urls = refreshed.best_download_urls(display.width, display.height)
            dest = self.cache_dir / build_cache_filename(refreshed)
            path, width, height = download_best_image(urls, dest, proxies=self.get_proxies())

            refreshed.cache_path = str(path)
            refreshed.width = width
            refreshed.height = height
            self.db.upsert_wallpaper(refreshed)
            return path, width, height

    def prefetch_cache(self, max_items: Optional[int] = None) -> int:
        limit = max(1, min(MAX_CACHE_IMAGES, max_items or self.cache_limit))
        available = self.db.list_available()
        if len(available) < limit:
            try:
                self.sync_provider(count=limit)
                available = self.db.list_available()
            except Exception:
                pass

        targets = available[:limit]
        downloaded = 0
        for item in targets:
            if self._has_local_file(item) is not None:
                continue
            try:
                self.ensure_local_image(item)
                downloaded += 1
            except Exception:
                continue

        self.db.cleanup_cache(
            self.cache_dir,
            max_items=limit,
            max_mb=self.config.cache_max_mb,
            keep_ids={self.config.current_wallpaper_id} if self.config.current_wallpaper_id else set(),
        )
        return downloaded

    def apply_wallpaper(
        self,
        item: WallpaperItem,
        record_history: bool = True,
        apply_to_desktop: bool = True,
    ) -> WallpaperItem:
        local_path, width, height = self.ensure_local_image(item)

        if apply_to_desktop:
            ok = apply_desktop_wallpaper(local_path, fit_mode=self.config.fit_mode)
            if not ok:
                raise RuntimeError("调用 Windows 系统接口设置壁纸失败")

        cache_str = (
            str(local_path)
            if local_path.parent.resolve() == self.cache_dir.resolve()
            else item.cache_path
        )
        self.db.mark_shown(
            item.id,
            cache_path=cache_str,
            width=width,
            height=height,
        )

        now = datetime.now()
        self.config.current_wallpaper_id = item.id
        self.config.last_rotation_at = now.isoformat(timespec="seconds")
        self.config.last_daily_date = now.strftime("%Y-%m-%d")
        self.save_config()

        if record_history:
            if not self._session_history or self._session_history[-1] != item.id:
                self._session_history.append(item.id)
                if len(self._session_history) > 30:
                    self._session_history = self._session_history[-30:]

        self.db.cleanup_cache(
            self.cache_dir,
            max_items=self.cache_limit,
            max_mb=self.config.cache_max_mb,
            keep_ids={item.id},
        )
        return self.db.get_wallpaper(item.id) or item

    def get_current_wallpaper(self) -> Optional[WallpaperItem]:
        if self.config.current_wallpaper_id:
            item = self.db.get_wallpaper(self.config.current_wallpaper_id)
            if item:
                return item
        history = self.db.list_history(limit=1)
        if history:
            return history[0]
        available = self.db.list_available()
        return available[0] if available else None

    def refresh_today(self, apply_to_desktop: bool = True) -> WallpaperItem:
        if self.config.favorites_only_rotation:
            favs = self.db.list_favorites()
            if favs:
                return self.next_wallpaper(apply_to_desktop=apply_to_desktop)

        items = self.sync_provider(count=self.cache_limit)
        candidates = [i for i in items if not i.is_blacklisted]
        if not candidates:
            candidates = self.db.list_available()
        if not candidates:
            raise RuntimeError("暂无可用壁纸，请检查网络连接后重试")
        return self.apply_wallpaper(candidates[0], apply_to_desktop=apply_to_desktop)

    def next_wallpaper(self, apply_to_desktop: bool = True) -> WallpaperItem:
        current_id = self.config.current_wallpaper_id

        if self.config.favorites_only_rotation:
            pool = self.db.list_favorites()
            if not pool:
                raise RuntimeError("“我的喜欢”为空，请先收藏壁纸或关闭仅收藏轮播")
        else:
            pool = self.db.list_available()
            if len(pool) <= 1:
                try:
                    self.sync_provider(count=self.cache_limit)
                    pool = self.db.list_available()
                except Exception:
                    pass
            if not pool:
                raise RuntimeError("暂无可用壁纸，请检查网络连接")

            cached_pool = [item for item in pool if self._has_local_file(item) is not None]
            if len(cached_pool) >= 2:
                pool = cached_pool

        if len(pool) == 1:
            return self.apply_wallpaper(pool[0], apply_to_desktop=apply_to_desktop)

        ids = [item.id for item in pool]
        if current_id in ids:
            next_idx = (ids.index(current_id) + 1) % len(pool)
        else:
            unseen = [item for item in pool if not item.last_shown_at and item.id != current_id]
            if unseen:
                return self.apply_wallpaper(unseen[0], apply_to_desktop=apply_to_desktop)
            next_idx = 0
        return self.apply_wallpaper(pool[next_idx], apply_to_desktop=apply_to_desktop)

    def previous_wallpaper(self, apply_to_desktop: bool = True) -> Optional[WallpaperItem]:
        current_id = self.config.current_wallpaper_id
        while self._session_history and self._session_history[-1] == current_id:
            self._session_history.pop()

        while self._session_history:
            prev_id = self._session_history.pop()
            item = self.db.get_wallpaper(prev_id)
            if item and not item.is_blacklisted and item.id != current_id:
                return self.apply_wallpaper(
                    item, record_history=False, apply_to_desktop=apply_to_desktop
                )

        history = self.db.list_history(limit=20)
        for item in history:
            if item.id != current_id:
                return self.apply_wallpaper(
                    item, record_history=False, apply_to_desktop=apply_to_desktop
                )

        pool = [item for item in self.db.list_available() if self._has_local_file(item) is not None]
        if len(pool) >= 2:
            ids = [i.id for i in pool]
            prev_idx = (ids.index(current_id) - 1) % len(pool) if current_id in ids else len(pool) - 1
            return self.apply_wallpaper(
                pool[prev_idx], record_history=False, apply_to_desktop=apply_to_desktop
            )
        return None

    def toggle_favorite(self, wallpaper_id: str) -> Tuple[WallpaperItem, bool, Optional[Path]]:
        item = self.db.get_wallpaper(wallpaper_id)
        if not item:
            raise ValueError("未找到对应壁纸记录")

        if item.is_favorite:
            self.db.set_favorite(item.id, False)
            updated = self.db.get_wallpaper(item.id) or item
            return updated, False, None

        local_path, _, _ = self.ensure_local_image(item)
        display = self.get_display_info()
        favorites_dir = Path(self.config.favorites_dir)
        saved_path = export_favorite_wallpaper(
            item=item,
            source_path=local_path,
            favorites_dir=favorites_dir,
            display_info=display,
            save_mode=self.config.save_resolution_mode,
        )
        self.db.set_favorite(item.id, True, favorite_path=str(saved_path))
        updated = self.db.get_wallpaper(item.id) or item
        return updated, True, saved_path

    def blacklist_wallpaper(self, wallpaper_id: str) -> None:
        self.db.set_blacklisted(wallpaper_id, True)

    def get_cache_stats(self) -> Tuple[int, float]:
        files = [p for p in self.cache_dir.glob("*") if p.is_file()]
        total_bytes = sum(p.stat().st_size for p in files)
        return len(files), round(total_bytes / (1024 * 1024), 2)

    def clear_cache_now(self) -> Tuple[int, float]:
        keep = {self.config.current_wallpaper_id} if self.config.current_wallpaper_id else set()
        removed_count, removed_bytes = self.db.cleanup_cache(
            self.cache_dir, max_items=0, max_mb=0, keep_ids=keep
        )
        return removed_count, round(removed_bytes / (1024 * 1024), 2)

    def should_auto_rotate(self, now: Optional[datetime] = None) -> bool:
        cfg = self.config
        if cfg.rotation_paused or cfg.schedule_mode == "manual":
            return False

        now = now or datetime.now()
        today_str = now.strftime("%Y-%m-%d")

        if cfg.schedule_mode == "daily":
            return cfg.last_daily_date != today_str

        if cfg.schedule_mode == "interval":
            if not cfg.last_rotation_at:
                return True
            try:
                last_dt = datetime.fromisoformat(cfg.last_rotation_at)
            except ValueError:
                return True
            delta = timedelta(hours=max(1, int(cfg.interval_hours)))
            return (now - last_dt) >= delta

        return False

    def set_autostart_enabled(self, enabled: bool) -> bool:
        self.config.autostart = enabled
        self.save_config()
        return self.sync_autostart_setting()

    def get_autostart_enabled(self) -> bool:
        return is_autostart_enabled() if self.config.autostart else False

    def sync_autostart_setting(self) -> bool:
        return set_autostart(
            enabled=self.config.autostart,
            silent=self.config.silent_on_autostart,
        )
