"""壁纸源抽象基类，便于后续零侵入扩展更多合法免费源."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict, List, Optional

from purepaper.models import WallpaperItem


class WallpaperProvider(ABC):
    provider_id: str = "base"
    display_name: str = "Base Provider"

    @abstractmethod
    def fetch_wallpapers(
        self,
        count: int = 8,
        proxies: Optional[Dict[str, str]] = None,
    ) -> List[WallpaperItem]:
        raise NotImplementedError
