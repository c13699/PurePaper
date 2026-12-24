"""WallpaperManager 核心流程、7 张缓存上限、定时策略与开机自启命令测试."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from PIL import Image

from purepaper.core.manager import WallpaperManager
from purepaper.models import DisplayInfo, WallpaperItem
from purepaper.providers.base import WallpaperProvider
from purepaper.system.autostart import build_autostart_command


class _FakeProvider(WallpaperProvider):
    provider_id = "bing"
    display_name = "Fake Bing"

    def __init__(self, items: List[WallpaperItem]) -> None:
        self._items = items

    def fetch_wallpapers(
        self, count: int = 8, proxies: Optional[Dict[str, str]] = None
    ) -> List[WallpaperItem]:
        return list(self._items[:count])


class TestManagerAndAutostart(unittest.TestCase):
    def test_favorite_download_untoggle_keeps_file_and_history_restore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img1 = root / "seed1.jpg"
            img2 = root / "seed2.jpg"
            Image.new("RGB", (3840, 2160), color=(20, 80, 160)).save(img1, format="JPEG")
            Image.new("RGB", (3840, 2160), color=(160, 80, 20)).save(img2, format="JPEG")

            items = [
                WallpaperItem(
                    id="bing:1",
                    source="bing",
                    date="2026-12-19",
                    title="第一张雪山",
                    cache_path=str(img1),
                ),
                WallpaperItem(
                    id="bing:2",
                    source="bing",
                    date="2026-12-18",
                    title="第二张海岸",
                    cache_path=str(img2),
                ),
            ]
            mgr = WallpaperManager(
                base_dir=root / "appdata",
                provider=_FakeProvider(items),
                display_info=DisplayInfo(width=2560, height=1440, scale_factor=1.5),
            )
            mgr.config.favorites_dir = str(root / "my_favorites")
            mgr.save_config()

            first = mgr.refresh_today(apply_to_desktop=False)
            self.assertEqual(first.id, "bing:1")

            fav_item, is_fav, saved_path = mgr.toggle_favorite(first.id)
            self.assertTrue(is_fav)
            self.assertTrue(fav_item.is_favorite)
            assert saved_path is not None
            self.assertTrue(saved_path.exists())
            self.assertEqual(saved_path.parent.resolve(), (root / "my_favorites").resolve())

            unfav_item, is_fav2, _ = mgr.toggle_favorite(first.id)
            self.assertFalse(is_fav2)
            self.assertFalse(unfav_item.is_favorite)
            self.assertTrue(saved_path.exists())

            second = mgr.next_wallpaper(apply_to_desktop=False)
            self.assertEqual(second.id, "bing:2")
            restored = mgr.previous_wallpaper(apply_to_desktop=False)
            assert restored is not None
            self.assertEqual(restored.id, "bing:1")

    def test_schedule_daily_and_interval(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = WallpaperManager(base_dir=Path(tmp))
            now = datetime(2026, 12, 19, 10, 0, 0)

            mgr.config.schedule_mode = "daily"
            mgr.config.last_daily_date = "2026-12-18"
            self.assertTrue(mgr.should_auto_rotate(now))

            mgr.config.last_daily_date = "2026-12-19"
            self.assertFalse(mgr.should_auto_rotate(now))

            mgr.config.schedule_mode = "interval"
            mgr.config.interval_hours = 3
            mgr.config.last_rotation_at = (now - timedelta(hours=2)).isoformat(timespec="seconds")
            self.assertFalse(mgr.should_auto_rotate(now))

            mgr.config.last_rotation_at = (now - timedelta(hours=4)).isoformat(timespec="seconds")
            self.assertTrue(mgr.should_auto_rotate(now))

            mgr.config.rotation_paused = True
            self.assertFalse(mgr.should_auto_rotate(now))

    def test_cache_cap_max_seven_images(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mgr = WallpaperManager(
                base_dir=root / "appdata",
                display_info=DisplayInfo(width=3440, height=1440, scale_factor=1.0),
            )
            self.assertEqual(mgr.cache_limit, 7)

            for i in range(10):
                img = mgr.cache_dir / f"img_{i}.jpg"
                Image.new("RGB", (64, 36), color=(i * 20, 100, 150)).save(img, format="JPEG")
                mgr.db.upsert_wallpaper(
                    WallpaperItem(
                        id=f"bing:{i}",
                        source="bing",
                        date=f"2026-12-{10 + i:02d}",
                        title=f"测试壁纸 {i}",
                        cache_path=str(img),
                        last_shown_at=f"2026-12-19T12:00:{i:02d}",
                    )
                )

            last_item = mgr.db.get_wallpaper("bing:9")
            assert last_item is not None
            mgr.apply_wallpaper(last_item, apply_to_desktop=False)
            cached_count, _ = mgr.get_cache_stats()
            self.assertLessEqual(cached_count, 7)

    def test_build_autostart_command_frozen_and_script(self) -> None:
        cmd_exe = build_autostart_command(
            silent=True,
            executable=r"C:\Apps\PurePaper.exe",
            is_frozen=True,
        )
        self.assertEqual(cmd_exe, r'"C:\Apps\PurePaper.exe" --silent')

        cmd_py = build_autostart_command(
            silent=True,
            executable=r"C:\Python314\pythonw.exe",
            script_path=Path(r"D:\Code\PurePaper\main.py"),
            is_frozen=False,
        )
        self.assertEqual(cmd_py, r'"C:\Python314\pythonw.exe" "D:\Code\PurePaper\main.py" --silent')


if __name__ == "__main__":
    unittest.main()
