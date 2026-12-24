"""Bing 每日壁纸源（官方公开接口，免费合法、国内直连快、支持 UHD 4K）."""

from __future__ import annotations

import re
from typing import Dict, List, Optional

import requests

from purepaper.models import WallpaperItem
from purepaper.providers.base import WallpaperProvider

BING_HOST = "https://www.bing.com"
BING_ARCHIVE_URL = f"{BING_HOST}/HPImageArchive.aspx"

BING_MARKETS = {
    "zh-CN": "中国（简体中文）",
    "en-US": "美国（English）",
    "ja-JP": "日本（日本語）",
    "de-DE": "德国（Deutsch）",
    "en-GB": "英国（English UK）",
}


def _format_bing_date(raw_date: str) -> str:
    raw_date = (raw_date or "").strip()
    if len(raw_date) == 8 and raw_date.isdigit():
        return f"{raw_date[0:4]}-{raw_date[4:6]}-{raw_date[6:8]}"
    return raw_date or "unknown"


def _split_copyright(copyright_text: str) -> tuple[str, str]:
    text = (copyright_text or "").strip()
    match = re.match(r"^(.*?)\s*[（(](©[^）)]+)[）)]\s*$", text)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return text, ""


def parse_bing_payload(payload: Dict, market: str = "zh-CN") -> List[WallpaperItem]:
    images = payload.get("images") if isinstance(payload, dict) else None
    if not isinstance(images, list):
        return []

    results: List[WallpaperItem] = []
    for img in images:
        if not isinstance(img, dict):
            continue
        urlbase = (img.get("urlbase") or "").strip()
        raw_url = (img.get("url") or "").strip()
        if not urlbase and not raw_url:
            continue

        date_str = _format_bing_date(img.get("enddate") or img.get("startdate") or "")
        hsh = (img.get("hsh") or "").strip()
        unique_suffix = hsh[:12] if hsh else re.sub(r"[^a-zA-Z0-9]", "", urlbase)[-12:]
        wid = f"bing:{market}:{date_str}:{unique_suffix}"

        copyright_full = (img.get("copyright") or "").strip()
        desc_from_cp, credit = _split_copyright(copyright_full)
        title = (img.get("title") or "").strip() or desc_from_cp or f"Bing 每日壁纸 {date_str}"
        description = desc_from_cp if desc_from_cp != title else copyright_full

        if urlbase:
            base_full = f"{BING_HOST}{urlbase}" if urlbase.startswith("/") else urlbase
            url_uhd = f"{base_full}_UHD.jpg"
            url_1920 = f"{base_full}_1920x1080.jpg"
            url_1366 = f"{base_full}_1366x768.jpg"
            resolution_urls = {
                "3840x2160": url_uhd,
                "1920x1080": url_1920,
                "1366x768": url_1366,
            }
        else:
            full_fallback = f"{BING_HOST}{raw_url}" if raw_url.startswith("/") else raw_url
            url_uhd = full_fallback
            url_1920 = full_fallback
            resolution_urls = {"1920x1080": full_fallback}

        copyright_link = (img.get("copyrightlink") or "").strip()
        if copyright_link.startswith("/"):
            copyright_link = f"{BING_HOST}{copyright_link}"

        results.append(
            WallpaperItem(
                id=wid,
                source="bing",
                date=date_str,
                title=title,
                description=description,
                copyright_text=credit or copyright_full,
                copyright_link=copyright_link,
                url_uhd=url_uhd,
                url_fallback=url_1920,
                resolution_urls=resolution_urls,
            )
        )
    return results


class BingWallpaperProvider(WallpaperProvider):
    provider_id = "bing"
    display_name = "Bing 每日壁纸"

    def __init__(self, market: str = "zh-CN", timeout: int = 15) -> None:
        self.market = market or "zh-CN"
        self.timeout = timeout

    def fetch_wallpapers(
        self,
        count: int = 8,
        proxies: Optional[Dict[str, str]] = None,
    ) -> List[WallpaperItem]:
        n = max(1, min(8, int(count)))
        params = {
            "format": "js",
            "idx": 0,
            "n": n,
            "mkt": self.market,
            "uhd": 1,
        }
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            )
        }
        resp = requests.get(
            BING_ARCHIVE_URL,
            params=params,
            headers=headers,
            proxies=proxies,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        payload = resp.json()
        return parse_bing_payload(payload, market=self.market)
