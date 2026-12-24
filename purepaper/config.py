"""配置读写与标准目录路径管理."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from purepaper import APP_NAME
from purepaper.models import AppConfig


def get_app_data_dir() -> Path:
    """返回应用本地数据目录 (%LOCALAPPDATA%\\PurePaper)."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        base = Path(local_app_data) / APP_NAME
    else:
        base = Path.home() / f".{APP_NAME.lower()}"
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_default_favorites_dir(create: bool = False) -> Path:
    """返回用户默认的喜欢壁纸保存目录（图片\\PurePaper）."""
    pictures = Path.home() / "Pictures"
    if not pictures.exists():
        pictures = Path.home()
    target = pictures / APP_NAME
    if create:
        target.mkdir(parents=True, exist_ok=True)
    return target


def get_cache_dir(base_dir: Optional[Path] = None) -> Path:
    path = (base_dir or get_app_data_dir()) / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_thumbs_dir(base_dir: Optional[Path] = None) -> Path:
    path = (base_dir or get_app_data_dir()) / "thumbs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_db_path(base_dir: Optional[Path] = None) -> Path:
    return (base_dir or get_app_data_dir()) / "purepaper.db"


def get_config_path(base_dir: Optional[Path] = None) -> Path:
    return (base_dir or get_app_data_dir()) / "config.json"


class ConfigManager:
    """应用配置持久化管理器."""

    def __init__(self, config_path: Optional[Path] = None) -> None:
        self.config_path = config_path or get_config_path()
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config: AppConfig = self.load()

    def load(self) -> AppConfig:
        if self.config_path.exists():
            try:
                raw = json.loads(self.config_path.read_text(encoding="utf-8"))
                cfg = AppConfig.from_dict(raw)
            except Exception:
                cfg = AppConfig()
        else:
            cfg = AppConfig()

        if not cfg.favorites_dir:
            cfg.favorites_dir = str(get_default_favorites_dir())
        return cfg

    def save(self, config: Optional[AppConfig] = None) -> None:
        if config is not None:
            self.config = config
        tmp_path = self.config_path.with_suffix(".json.tmp")
        tmp_path.write_text(
            json.dumps(self.config.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp_path, self.config_path)
