"""全局快捷键（Windows RegisterHotKey）。

游戏 / League Client 处于前台时主窗口没有焦点，Qt 的普通 QShortcut
收不到按键，因此这里用系统级热键 + Qt 原生消息过滤器实现。
"""

from __future__ import annotations

import ctypes
import sys
from typing import Callable, Optional

from src.utils.logger import get_logger

logger = get_logger(__name__)

try:  # pragma: no cover
    from PySide6 import QtCore

    PYSIDE6_AVAILABLE = True
except ImportError:  # pragma: no cover
    QtCore = None
    PYSIDE6_AVAILABLE = False


WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000
VK_F8 = 0x77
#: 测试 T 级徽章预览的全局快捷键
TIER_PREVIEW_HOTKEY_ID = 0x4C48          # 任意进程内唯一 ID
TIER_PREVIEW_HOTKEY_LABEL = "F8"


if PYSIDE6_AVAILABLE:  # pragma: no cover

    class _HotkeyMessageFilter(QtCore.QAbstractNativeEventFilter):
        def __init__(self, hotkey_id: int, callback: Callable[[], None]) -> None:
            super().__init__()
            self._hotkey_id = int(hotkey_id)
            self._callback = callback

        def nativeEventFilter(self, eventType, message):  # noqa: N802 - Qt API
            try:
                event_type = bytes(eventType)
            except Exception:  # noqa: BLE001
                return False, 0
            if event_type not in (b"windows_generic_MSG",
                                  b"windows_dispatcher_MSG"):
                return False, 0
            try:
                from ctypes import wintypes

                msg = ctypes.cast(int(message),
                                  ctypes.POINTER(wintypes.MSG)).contents
            except Exception:  # noqa: BLE001
                return False, 0
            if (int(msg.message) == WM_HOTKEY
                    and int(msg.wParam) == self._hotkey_id):
                try:
                    self._callback()
                except Exception:  # noqa: BLE001
                    logger.exception("全局快捷键回调失败")
                return True, 0
            return False, 0


class GlobalHotkey:
    """注册一个系统级热键；Windows 之外或注册失败时静默降级为不可用。"""

    def __init__(self, callback: Callable[[], None], *,
                 hotkey_id: int = TIER_PREVIEW_HOTKEY_ID,
                 vk: int = VK_F8, modifiers: int = MOD_NOREPEAT) -> None:
        self.callback = callback
        self.hotkey_id = int(hotkey_id)
        self.vk = int(vk)
        self.modifiers = int(modifiers)
        self._filter: Optional[object] = None
        self._registered = False

    @property
    def registered(self) -> bool:
        return self._registered

    def register(self) -> bool:
        if self._registered:
            return True
        if sys.platform != "win32" or not PYSIDE6_AVAILABLE:
            return False
        application = QtCore.QCoreApplication.instance()
        if application is None:
            logger.warning("全局快捷键注册失败：QApplication 尚未创建")
            return False
        try:
            user32 = ctypes.windll.user32
            user32.UnregisterHotKey(None, self.hotkey_id)
            ok = user32.RegisterHotKey(None, self.hotkey_id,
                                       self.modifiers, self.vk)
        except Exception as exc:  # noqa: BLE001
            logger.warning("全局快捷键注册异常: %s", exc)
            return False
        if not ok:
            logger.warning("全局快捷键 %s 注册失败（可能被其他程序占用）",
                           TIER_PREVIEW_HOTKEY_LABEL)
            return False
        event_filter = _HotkeyMessageFilter(self.hotkey_id, self.callback)
        application.installNativeEventFilter(event_filter)
        self._filter = event_filter
        self._registered = True
        logger.info("全局快捷键 %s 已注册（测试 T 级徽章显示）",
                    TIER_PREVIEW_HOTKEY_LABEL)
        return True

    def unregister(self) -> None:
        if not self._registered:
            return
        self._registered = False
        if PYSIDE6_AVAILABLE:
            application = QtCore.QCoreApplication.instance()
            if application is not None and self._filter is not None:
                try:
                    application.removeNativeEventFilter(self._filter)
                except Exception:  # noqa: BLE001
                    logger.debug("移除快捷键过滤器失败", exc_info=True)
            self._filter = None
        if sys.platform == "win32":
            try:
                ctypes.windll.user32.UnregisterHotKey(None, self.hotkey_id)
            except Exception:  # noqa: BLE001
                logger.debug("注销全局快捷键失败", exc_info=True)


__all__ = [
    "GlobalHotkey",
    "TIER_PREVIEW_HOTKEY_ID",
    "TIER_PREVIEW_HOTKEY_LABEL",
    "VK_F8",
    "MOD_NOREPEAT",
    "WM_HOTKEY",
]
