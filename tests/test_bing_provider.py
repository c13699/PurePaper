"""Bing 壁纸源解析与桌面悬停搜索链接生成测试."""

import unittest

from purepaper.providers.bing import parse_bing_payload
from purepaper.ui.desktop_widget import build_visual_search_url, build_wallpaper_search_url


class TestBingProvider(unittest.TestCase):
    def test_parse_bing_payload_builds_uhd_and_metadata(self) -> None:
        sample = {
            "images": [
                {
                    "startdate": "20261219",
                    "enddate": "20261219",
                    "urlbase": "/th?id=OHR.AlpsWinter_ZH-CN1234567890",
                    "url": "/th?id=OHR.AlpsWinter_ZH-CN1234567890_1920x1080.jpg",
                    "title": "冬日阿尔卑斯山脉",
                    "copyright": "瑞士阿尔卑斯山雪景 (© Jane Doe/Getty Images)",
                    "copyrightlink": "/search?q=Alps",
                    "hsh": "abcdef1234567890fedcba",
                }
            ]
        }

        items = parse_bing_payload(sample, market="zh-CN")
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item.date, "2026-12-19")
        self.assertEqual(item.title, "冬日阿尔卑斯山脉")
        self.assertEqual(item.copyright_text, "© Jane Doe/Getty Images")
        self.assertTrue(item.url_uhd.endswith("_UHD.jpg"))
        self.assertTrue(item.url_fallback.endswith("_1920x1080.jpg"))

        urls = item.best_download_urls(3840, 2160)
        self.assertEqual(urls[0], item.url_uhd)
        self.assertIn(item.url_fallback, urls)

        # Bing 模式优先搜索照片具体地点与内容描述，而非宽泛的 copyrightlink
        bing_url = build_wallpaper_search_url(item, "bing")
        self.assertTrue(bing_url.startswith("https://www.bing.com/search?q="))
        self.assertNotEqual(bing_url, "https://www.bing.com/search?q=Alps")

        # Google 模式构造 Google 搜索链接
        google_url = build_wallpaper_search_url(item, "google")
        self.assertTrue(google_url.startswith("https://www.google.com/search?q="))

        # 以图搜图（Bing 识图 / Google Lens）
        bing_vis = build_visual_search_url(item, "bing")
        self.assertIn("iss=sbi", bing_vis)
        google_vis = build_visual_search_url(item, "google")
        self.assertTrue(google_vis.startswith("https://lens.google.com/uploadbyurl?url="))


if __name__ == "__main__":
    unittest.main()
