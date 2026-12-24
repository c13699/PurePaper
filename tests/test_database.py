"""SQLite 历史、收藏、黑名单与安全缓存清理测试."""

import tempfile
import unittest
from pathlib import Path

from purepaper.database import WallpaperDatabase
from purepaper.models import WallpaperItem


class TestDatabase(unittest.TestCase):
    def test_upsert_preserves_favorite_and_blacklist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = WallpaperDatabase(Path(tmp) / "test.db")
            item = WallpaperItem(
                id="bing:1",
                source="bing",
                date="2026-12-19",
                title="初始标题",
            )
            db.upsert_wallpaper(item)
            db.set_favorite("bing:1", True, favorite_path="D:/Fav/1.jpg")

            refreshed = WallpaperItem(
                id="bing:1",
                source="bing",
                date="2026-12-19",
                title="更新标题",
            )
            db.upsert_wallpaper(refreshed)
            saved = db.get_wallpaper("bing:1")
            assert saved is not None
            self.assertTrue(saved.is_favorite)
            self.assertEqual(saved.favorite_path, "D:/Fav/1.jpg")
            self.assertEqual(saved.title, "更新标题")

    def test_cleanup_cache_evicts_oldest_and_never_touches_favorites(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache_dir = root / "cache"
            fav_dir = root / "favorites"
            cache_dir.mkdir()
            fav_dir.mkdir()
            db = WallpaperDatabase(root / "test.db")

            fav_file = fav_dir / "precious.jpg"
            fav_file.write_bytes(b"x" * 2048)

            for i in range(5):
                cfile = cache_dir / f"c{i}.jpg"
                cfile.write_bytes(b"a" * 1024)
                item = WallpaperItem(
                    id=f"w{i}",
                    source="bing",
                    date=f"2026-12-1{i}",
                    title=f"壁纸 {i}",
                    cache_path=str(cfile),
                    favorite_path=str(fav_file) if i == 0 else "",
                    last_shown_at=f"2026-12-19T10:00:0{i}",
                )
                db.upsert_wallpaper(item)

            removed, _ = db.cleanup_cache(
                cache_dir, max_items=2, max_mb=100, keep_ids={"w0"}
            )
            self.assertEqual(removed, 3)
            self.assertTrue((cache_dir / "c0.jpg").exists())
            self.assertTrue((cache_dir / "c4.jpg").exists())
            self.assertTrue(fav_file.exists())


if __name__ == "__main__":
    unittest.main()
