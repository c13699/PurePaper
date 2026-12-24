"""SQLite 数据持久化层：历史壁纸、收藏、黑名单与缓存自动清理."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, List, Optional, Tuple

from purepaper.models import WallpaperItem


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class WallpaperDatabase:
    """轻量单文件 SQLite 数据库."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(str(self.db_path))) as conn:
            conn.row_factory = sqlite3.Row
            with conn:
                yield conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS wallpapers (
                    id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    date TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    copyright_text TEXT DEFAULT '',
                    copyright_link TEXT DEFAULT '',
                    url_uhd TEXT DEFAULT '',
                    url_fallback TEXT DEFAULT '',
                    resolution_urls TEXT DEFAULT '{}',
                    width INTEGER DEFAULT 0,
                    height INTEGER DEFAULT 0,
                    cache_path TEXT DEFAULT '',
                    thumb_path TEXT DEFAULT '',
                    is_favorite INTEGER DEFAULT 0,
                    favorite_path TEXT DEFAULT '',
                    is_blacklisted INTEGER DEFAULT 0,
                    last_shown_at TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_wallpapers_date ON wallpapers(date DESC)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_wallpapers_shown ON wallpapers(last_shown_at DESC)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_wallpapers_fav ON wallpapers(is_favorite)"
            )

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> WallpaperItem:
        try:
            res_urls = json.loads(row["resolution_urls"] or "{}")
        except Exception:
            res_urls = {}
        return WallpaperItem(
            id=row["id"],
            source=row["source"],
            date=row["date"],
            title=row["title"],
            description=row["description"] or "",
            copyright_text=row["copyright_text"] or "",
            copyright_link=row["copyright_link"] or "",
            url_uhd=row["url_uhd"] or "",
            url_fallback=row["url_fallback"] or "",
            resolution_urls=res_urls,
            width=int(row["width"] or 0),
            height=int(row["height"] or 0),
            cache_path=row["cache_path"] or "",
            thumb_path=row["thumb_path"] or "",
            is_favorite=bool(row["is_favorite"]),
            favorite_path=row["favorite_path"] or "",
            is_blacklisted=bool(row["is_blacklisted"]),
            last_shown_at=row["last_shown_at"] or "",
            created_at=row["created_at"] or "",
        )

    def upsert_wallpaper(self, item: WallpaperItem) -> WallpaperItem:
        """插入或更新壁纸元数据，保留已有的本地收藏、黑名单、缓存和展示记录."""
        existing = self.get_wallpaper(item.id)
        now = _now_iso()
        if existing:
            item.cache_path = item.cache_path or existing.cache_path
            item.thumb_path = item.thumb_path or existing.thumb_path
            item.width = item.width or existing.width
            item.height = item.height or existing.height
            item.is_favorite = existing.is_favorite or item.is_favorite
            item.favorite_path = item.favorite_path or existing.favorite_path
            item.is_blacklisted = existing.is_blacklisted or item.is_blacklisted
            item.last_shown_at = item.last_shown_at or existing.last_shown_at
            item.created_at = existing.created_at or now
        else:
            item.created_at = item.created_at or now

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO wallpapers (
                    id, source, date, title, description, copyright_text, copyright_link,
                    url_uhd, url_fallback, resolution_urls, width, height,
                    cache_path, thumb_path, is_favorite, favorite_path,
                    is_blacklisted, last_shown_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    source=excluded.source,
                    date=excluded.date,
                    title=excluded.title,
                    description=excluded.description,
                    copyright_text=excluded.copyright_text,
                    copyright_link=excluded.copyright_link,
                    url_uhd=excluded.url_uhd,
                    url_fallback=excluded.url_fallback,
                    resolution_urls=excluded.resolution_urls,
                    width=excluded.width,
                    height=excluded.height,
                    cache_path=excluded.cache_path,
                    thumb_path=excluded.thumb_path,
                    is_favorite=excluded.is_favorite,
                    favorite_path=excluded.favorite_path,
                    is_blacklisted=excluded.is_blacklisted,
                    last_shown_at=excluded.last_shown_at
                """,
                (
                    item.id,
                    item.source,
                    item.date,
                    item.title,
                    item.description,
                    item.copyright_text,
                    item.copyright_link,
                    item.url_uhd,
                    item.url_fallback,
                    json.dumps(item.resolution_urls, ensure_ascii=False),
                    item.width,
                    item.height,
                    item.cache_path,
                    item.thumb_path,
                    1 if item.is_favorite else 0,
                    item.favorite_path,
                    1 if item.is_blacklisted else 0,
                    item.last_shown_at,
                    item.created_at,
                ),
            )
        return item

    def get_wallpaper(self, wallpaper_id: str) -> Optional[WallpaperItem]:
        if not wallpaper_id:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM wallpapers WHERE id = ?", (wallpaper_id,)
            ).fetchone()
        return self._row_to_item(row) if row else None

    def mark_shown(
        self,
        wallpaper_id: str,
        cache_path: Optional[str] = None,
        thumb_path: Optional[str] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
    ) -> None:
        now = _now_iso()
        fields = ["last_shown_at = ?"]
        values: list = [now]
        if cache_path is not None:
            fields.append("cache_path = ?")
            values.append(cache_path)
        if thumb_path is not None:
            fields.append("thumb_path = ?")
            values.append(thumb_path)
        if width is not None and width > 0:
            fields.append("width = ?")
            values.append(width)
        if height is not None and height > 0:
            fields.append("height = ?")
            values.append(height)
        values.append(wallpaper_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE wallpapers SET {', '.join(fields)} WHERE id = ?",
                tuple(values),
            )

    def set_favorite(
        self, wallpaper_id: str, is_favorite: bool, favorite_path: Optional[str] = None
    ) -> None:
        with self._connect() as conn:
            if favorite_path is not None:
                conn.execute(
                    "UPDATE wallpapers SET is_favorite = ?, favorite_path = ? WHERE id = ?",
                    (1 if is_favorite else 0, favorite_path, wallpaper_id),
                )
            else:
                conn.execute(
                    "UPDATE wallpapers SET is_favorite = ? WHERE id = ?",
                    (1 if is_favorite else 0, wallpaper_id),
                )

    def set_blacklisted(self, wallpaper_id: str, is_blacklisted: bool = True) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE wallpapers SET is_blacklisted = ? WHERE id = ?",
                (1 if is_blacklisted else 0, wallpaper_id),
            )

    def list_available(self, include_blacklisted: bool = False) -> List[WallpaperItem]:
        query = "SELECT * FROM wallpapers"
        if not include_blacklisted:
            query += " WHERE is_blacklisted = 0"
        query += " ORDER BY date DESC, created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query).fetchall()
        return [self._row_to_item(r) for r in rows]

    def list_history(self, limit: int = 100) -> List[WallpaperItem]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM wallpapers
                WHERE last_shown_at != '' AND is_blacklisted = 0
                ORDER BY last_shown_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._row_to_item(r) for r in rows]

    def list_favorites(self) -> List[WallpaperItem]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM wallpapers
                WHERE is_favorite = 1
                ORDER BY date DESC, created_at DESC
                """
            ).fetchall()
        return [self._row_to_item(r) for r in rows]

    def cleanup_cache(
        self,
        cache_dir: Path,
        max_items: int = 7,
        max_mb: int = 120,
        keep_ids: Optional[set[str]] = None,
    ) -> Tuple[int, int]:
        """按 LRU 清理超出数量或空间上限的临时缓存文件（绝不删除用户的 favorite_path）."""
        keep_ids = keep_ids or set()
        cache_dir = Path(cache_dir).resolve()
        max_bytes = max(1, max_mb) * 1024 * 1024

        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, cache_path, last_shown_at, created_at
                FROM wallpapers
                WHERE cache_path != ''
                ORDER BY
                    CASE WHEN last_shown_at != '' THEN last_shown_at ELSE created_at END DESC
                """
            ).fetchall()

        entries: List[Tuple[str, Path, int]] = []
        for row in rows:
            p = Path(row["cache_path"])
            if p.exists() and p.is_file():
                try:
                    p.resolve().relative_to(cache_dir)
                    entries.append((row["id"], p, p.stat().st_size))
                except ValueError:
                    pass

        total_bytes = sum(size for _, _, size in entries)
        kept_count = len(entries)
        removed_files = 0
        removed_bytes = 0
        cleared_ids: List[str] = []

        for wid, path, size in reversed(entries):
            if kept_count <= max_items and total_bytes <= max_bytes:
                break
            if wid in keep_ids:
                continue
            try:
                path.unlink(missing_ok=True)
                removed_files += 1
                removed_bytes += size
                total_bytes -= size
                kept_count -= 1
                cleared_ids.append(wid)
            except OSError:
                continue

        if cleared_ids:
            with self._connect() as conn:
                conn.executemany(
                    "UPDATE wallpapers SET cache_path = '' WHERE id = ?",
                    [(wid,) for wid in cleared_ids],
                )

        return removed_files, removed_bytes
