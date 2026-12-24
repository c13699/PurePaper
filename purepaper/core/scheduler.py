"""异步任务调度与 Qt 控制器桥接（后台 7 张预缓存、秒切、定时轮换、弱网退避重试）."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal, Slot

from purepaper.core.manager import WallpaperManager
from purepaper.models import WallpaperItem


class _WorkerSignals(QObject):
    finished = Signal(object)
    error = Signal(str)


class _FunctionWorker(QRunnable):
    def __init__(self, fn: Callable, *args, **kwargs) -> None:
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = _WorkerSignals()

    @Slot()
    def run(self) -> None:
        try:
            result = self.fn(*self.args, **self.kwargs)
            self.signals.finished.emit(result)
        except Exception as exc:
            self.signals.error.emit(str(exc))


class WallpaperController(QObject):
    wallpaper_changed = Signal(object)
    favorite_saved = Signal(object, str)
    favorite_removed = Signal(object)
    status_message = Signal(str, bool)
    config_changed = Signal()

    RETRY_DELAYS_SEC = (15, 30, 60, 300)

    def __init__(self, manager: WallpaperManager, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.manager = manager
        self.pool = QThreadPool.globalInstance()
        self._retry_index = 0
        self._prefetching = False
        self._active_workers: set[_FunctionWorker] = set()

        self._schedule_timer = QTimer(self)
        self._schedule_timer.setInterval(60 * 1000)
        self._schedule_timer.timeout.connect(self._on_schedule_tick)
        self._schedule_timer.start()

        self._retry_timer = QTimer(self)
        self._retry_timer.setSingleShot(True)
        self._retry_timer.timeout.connect(self._on_silent_retry)

    def _run_async(
        self,
        fn: Callable,
        on_success: Optional[Callable] = None,
        on_error: Optional[Callable[[str], None]] = None,
        silent_error: bool = False,
    ) -> None:
        worker = _FunctionWorker(fn)
        self._active_workers.add(worker)

        def _cleanup() -> None:
            self._active_workers.discard(worker)

        def _handle_ok(res) -> None:
            _cleanup()
            if on_success:
                on_success(res)

        def _handle_err(msg: str) -> None:
            _cleanup()
            if on_error:
                on_error(msg)
            elif not silent_error:
                self.status_message.emit(msg, True)

        worker.signals.finished.connect(_handle_ok)
        worker.signals.error.connect(_handle_err)
        self.pool.start(worker)

    def startup_check(self, silent: bool = True) -> None:
        current = self.manager.get_current_wallpaper()
        if current:
            self.wallpaper_changed.emit(current)

        if not current or self.manager.should_auto_rotate():
            self._sync_with_backoff(silent=silent)
        else:
            self.trigger_prefetch()

    def trigger_prefetch(self) -> None:
        if self._prefetching:
            return
        self._prefetching = True

        def _done(_count) -> None:
            self._prefetching = False

        def _err(_msg: str) -> None:
            self._prefetching = False

        self._run_async(
            self.manager.prefetch_cache,
            on_success=_done,
            on_error=_err,
            silent_error=True,
        )

    def _sync_with_backoff(self, silent: bool = True) -> None:
        def _ok(item: WallpaperItem) -> None:
            self._retry_index = 0
            self.wallpaper_changed.emit(item)
            self.trigger_prefetch()

        def _err(msg: str) -> None:
            if self._retry_index < len(self.RETRY_DELAYS_SEC):
                delay = self.RETRY_DELAYS_SEC[self._retry_index]
                self._retry_index += 1
                self._retry_timer.start(delay * 1000)
            if not silent:
                self.status_message.emit(f"网络暂不可用，稍后自动重试（{msg}）", True)

        self._run_async(
            self.manager.refresh_today,
            on_success=_ok,
            on_error=_err,
            silent_error=silent,
        )

    @Slot()
    def _on_silent_retry(self) -> None:
        self._sync_with_backoff(silent=True)

    @Slot()
    def _on_schedule_tick(self) -> None:
        if not self.manager.should_auto_rotate():
            return
        if self.manager.config.schedule_mode == "daily":
            self._sync_with_backoff(silent=True)
        elif self.manager.config.schedule_mode == "interval":
            self.next_wallpaper(silent=True)

    def refresh_today(self) -> None:
        def _ok(item: WallpaperItem) -> None:
            self.wallpaper_changed.emit(item)
            self.trigger_prefetch()

        self._run_async(self.manager.refresh_today, on_success=_ok)

    def next_wallpaper(self, silent: bool = False) -> None:
        def _ok(item: WallpaperItem) -> None:
            self.wallpaper_changed.emit(item)
            self.trigger_prefetch()

        self._run_async(self.manager.next_wallpaper, on_success=_ok, silent_error=silent)

    def previous_wallpaper(self) -> None:
        def _ok(item: Optional[WallpaperItem]) -> None:
            if item is None:
                self.status_message.emit("没有更早的壁纸可恢复", False)
                return
            self.wallpaper_changed.emit(item)

        self._run_async(self.manager.previous_wallpaper, on_success=_ok)

    def toggle_favorite(self, wallpaper_id: Optional[str] = None) -> None:
        target_id = wallpaper_id or self.manager.config.current_wallpaper_id
        if not target_id:
            self.status_message.emit("当前暂无可收藏的壁纸", True)
            return

        def _ok(result) -> None:
            updated, is_fav, saved_path = result
            if updated.id == self.manager.config.current_wallpaper_id:
                self.wallpaper_changed.emit(updated)
            if is_fav and saved_path:
                self.favorite_saved.emit(updated, str(saved_path))
                self.status_message.emit(f"已保存高清壁纸：{Path(saved_path).name}", False)
            else:
                self.favorite_removed.emit(updated)
                self.status_message.emit("已取消收藏（本地图片保留未删）", False)

        self._run_async(lambda: self.manager.toggle_favorite(target_id), on_success=_ok)

    def set_autostart(self, enabled: bool) -> bool:
        ok = self.manager.set_autostart_enabled(enabled)
        self.config_changed.emit()
        if ok:
            msg = "已开启开机自启动" if enabled else "已取消开机自启动"
            self.status_message.emit(msg, False)
        else:
            self.status_message.emit("更新开机自启动失败", True)
        return ok

    def reapply_current_fit_mode(self) -> None:
        current = self.manager.get_current_wallpaper()
        if not current:
            return
        self._run_async(
            lambda: self.manager.apply_wallpaper(current, record_history=False),
            on_success=self.wallpaper_changed.emit,
        )
