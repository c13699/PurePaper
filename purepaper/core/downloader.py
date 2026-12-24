"""高清壁纸下载、安全命名去重、缩略图生成与可选按屏精准裁剪."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
from pathlib import Path
from typing import Dict, Iterable, Optional, Tuple

import requests
from PIL import Image, ImageOps

from purepaper.models import DisplayInfo, WallpaperItem

INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
WHITESPACE_RUN = re.compile(r"\s+")

SOURCE_LABELS = {
    "bing": "Bing",
}


def sanitize_filename(text: str, max_len: int = 60) -> str:
    cleaned = INVALID_FILENAME_CHARS.sub("_", (text or "").strip())
    cleaned = WHITESPACE_RUN.sub(" ", cleaned).strip(" ._-")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" ._-")
    return cleaned or "wallpaper"


def build_cache_filename(item: WallpaperItem) -> str:
    digest = hashlib.sha1(item.id.encode("utf-8")).hexdigest()[:12]
    safe_date = sanitize_filename(item.date, max_len=16)
    return f"{safe_date}_{item.source}_{digest}.jpg"


def build_favorite_filename(item: WallpaperItem, width: int, height: int) -> str:
    safe_date = sanitize_filename(item.date, max_len=16)
    source_tag = SOURCE_LABELS.get(item.source.lower(), sanitize_filename(item.source, 16))
    safe_title = sanitize_filename(item.title, max_len=50)
    res_tag = f"{width}x{height}" if (width > 0 and height > 0) else "HD"
    return f"{safe_date}_{source_tag}_{safe_title}_{res_tag}.jpg"


def inspect_image_size(image_path: Path) -> Tuple[int, int]:
    with Image.open(image_path) as img:
        img.verify()
    with Image.open(image_path) as img:
        return int(img.width), int(img.height)


def download_best_image(
    urls: Iterable[str],
    dest_path: Path,
    proxies: Optional[Dict[str, str]] = None,
    timeout: int = 25,
) -> Tuple[Path, int, int]:
    dest_path = Path(dest_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_suffix(".download.tmp")

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        )
    }

    last_error: Optional[Exception] = None
    for url in urls:
        if not url:
            continue
        try:
            with requests.get(
                url,
                headers=headers,
                proxies=proxies,
                timeout=timeout,
                stream=True,
            ) as resp:
                resp.raise_for_status()
                with open(tmp_path, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)

            width, height = inspect_image_size(tmp_path)
            os.replace(tmp_path, dest_path)
            return dest_path, width, height
        except Exception as exc:
            last_error = exc
            tmp_path.unlink(missing_ok=True)

    raise RuntimeError(f"无法下载高清壁纸：{last_error or '无可用下载地址'}")


def export_favorite_wallpaper(
    item: WallpaperItem,
    source_path: Path,
    favorites_dir: Path,
    display_info: DisplayInfo,
    save_mode: str = "original",
) -> Path:
    source_path = Path(source_path)
    favorites_dir = Path(favorites_dir)
    favorites_dir.mkdir(parents=True, exist_ok=True)

    src_w, src_h = inspect_image_size(source_path)

    if save_mode == "crop_to_screen" and display_info.width > 0 and display_info.height > 0:
        out_w, out_h = display_info.width, display_info.height
        target_name = build_favorite_filename(item, out_w, out_h)
        target_path = favorites_dir / target_name
        if target_path.exists() and target_path.stat().st_size > 0:
            return target_path

        tmp_path = target_path.with_suffix(".crop.tmp.jpg")
        with Image.open(source_path) as img:
            rgb = img.convert("RGB")
            cropped = ImageOps.fit(
                rgb,
                (out_w, out_h),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5),
            )
            cropped.save(
                tmp_path,
                format="JPEG",
                quality=95,
                subsampling=0,
                optimize=True,
            )
        os.replace(tmp_path, target_path)
        return target_path

    target_name = build_favorite_filename(item, src_w, src_h)
    target_path = favorites_dir / target_name
    if target_path.exists() and target_path.stat().st_size > 0:
        return target_path

    tmp_path = target_path.with_suffix(".copy.tmp")
    shutil.copy2(source_path, tmp_path)
    os.replace(tmp_path, target_path)
    return target_path
