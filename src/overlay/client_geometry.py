"""Windows League Client 窗口位置探测。

选人界面的备选席位于 League Client 窗口内；Overlay 则是覆盖整块屏幕的
透明窗口。因此徽章位置必须相对 ``RCLIENT`` 窗口计算，不能假定客户端
永远全屏或永远位于屏幕左上角。
"""

from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class ClientWindowRect:
    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height


def league_client_window_rect() -> ClientWindowRect | None:
    """返回可见 League Client (``RCLIENT``) 的屏幕像素矩形。

    找不到、窗口最小化或不在 Windows 时返回 ``None``，调用方应回退到
    当前屏幕尺寸。
    """
    if sys.platform != "win32":  # pragma: no cover - 项目只在 Windows 发布
        return None

    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list[ClientWindowRect] = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND,
                                       wintypes.LPARAM)

    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        class_name = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, class_name, len(class_name))
        if class_name.value != "RCLIENT":
            return True
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        width = int(rect.right - rect.left)
        height = int(rect.bottom - rect.top)
        if width >= 640 and height >= 360:
            found.append(ClientWindowRect(
                left=int(rect.left), top=int(rect.top),
                width=width, height=height))
        return True

    try:
        user32.EnumWindows(callback_type(callback), 0)
    except (AttributeError, OSError):
        return None
    if not found:
        return None
    # 正常只会有一个；若 Riot 残留多个窗口，选面积最大的可见客户端。
    return max(found, key=lambda item: item.width * item.height)


__all__ = ["ClientWindowRect", "league_client_window_rect"]
