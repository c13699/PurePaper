"""下载命名净化、去重及原图/按屏精准裁剪导出测试."""

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from purepaper.core.downloader import (
    build_favorite_filename,
    export_favorite_wallpaper,
    inspect_image_size,
    sanitize_filename,
)
from purepaper.models import DisplayInfo, WallpaperItem


class TestDownloader(unittest.TestCase):
    def test_sanitize_filename_removes_windows_illegal_chars(self) -> None:
        raw = '  阿尔卑斯: "雪山" / 2026*?<>|   '
        safe = sanitize_filename(raw)
        for ch in '<>:"/\\|?*':
            self.assertNotIn(ch, safe)
        self.assertTrue(safe.startswith("阿尔卑斯"))

    def test_export_original_and_deduplication(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "src_uhd.jpg"
            Image.new("RGB", (3840, 2160), color=(30, 120, 200)).save(src, format="JPEG")

            item = WallpaperItem(
                id="bing:zh-CN:2026-12-19:abc",
                source="bing",
                date="2026-12-19",
                title="雪山日出: 测试",
            )
            fav_dir = tmp_dir / "favorites"
            display = DisplayInfo(width=2560, height=1440, scale_factor=1.5)

            out1 = export_favorite_wallpaper(item, src, fav_dir, display, save_mode="original")
            self.assertTrue(out1.exists())
            self.assertEqual(inspect_image_size(out1), (3840, 2160))
            self.assertIn("3840x2160.jpg", out1.name)

            out2 = export_favorite_wallpaper(item, src, fav_dir, display, save_mode="original")
            self.assertEqual(out1, out2)

    def test_export_crop_to_screen_exact_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "src_uhd.jpg"
            Image.new("RGB", (3840, 2160), color=(50, 180, 100)).save(src, format="JPEG")

            item = WallpaperItem(
                id="bing:zh-CN:2026-12-19:crop",
                source="bing",
                date="2026-12-19",
                title="森林晨雾",
            )
            fav_dir = tmp_dir / "favorites"
            display = DisplayInfo(width=2560, height=1600, scale_factor=1.5)

            out = export_favorite_wallpaper(
                item, src, fav_dir, display, save_mode="crop_to_screen"
            )
            self.assertTrue(out.exists())
            self.assertEqual(inspect_image_size(out), (2560, 1600))
            self.assertEqual(out.name, build_favorite_filename(item, 2560, 1600))


if __name__ == "__main__":
    unittest.main()
