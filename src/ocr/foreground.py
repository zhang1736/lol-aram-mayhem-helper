"""League 游戏窗口前台检测。

高频扫描期间如果玩家切到浏览器或桌面，mss 会截到非游戏内容。此时暂停
OCR，避免把网页文字写入槽位识别状态。
"""

from __future__ import annotations

import ctypes
import os
import sys


def should_scan_foreground(foreground_exe: str | None,
                           game_running: bool) -> bool:
    """纯决策函数：前台是 League 游戏时才允许 OCR。"""
    if not game_running:
        # 自动测试或进程切换的短暂空档不要永久停扫。
        return True
    if not foreground_exe:
        return False
    return os.path.basename(foreground_exe).lower() == "league of legends.exe"


def league_game_is_foreground() -> bool:
    """返回 League of Legends 游戏窗口是否处于前台。"""
    if sys.platform != "win32":  # pragma: no cover
        return True

    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.GetForegroundWindow.restype = wintypes.HWND
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [
        wintypes.DWORD, wintypes.BOOL, wintypes.DWORD,
    ]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [
        wintypes.DWORD, wintypes.DWORD,
    ]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    def process_name(pid: int) -> str | None:
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,
                                      False, int(pid))
        if not handle:
            return None
        try:
            size = wintypes.DWORD(32768)
            buffer = ctypes.create_unicode_buffer(size.value)
            if not kernel32.QueryFullProcessImageNameW(
                    handle, 0, buffer, ctypes.byref(size)):
                return None
            return buffer.value
        finally:
            kernel32.CloseHandle(handle)

    hwnd = user32.GetForegroundWindow()
    foreground_pid = wintypes.DWORD(0)
    if hwnd:
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(foreground_pid))
    foreground_exe = process_name(
        foreground_pid.value if foreground_pid.value else 0)

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    TH32CS_SNAPPROCESS = 0x00000002
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    game_running = False
    invalid_handle = ctypes.c_void_p(-1).value
    if snapshot and snapshot != invalid_handle:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        try:
            has_entry = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
            while has_entry:
                if str(entry.szExeFile).lower() == "league of legends.exe":
                    game_running = True
                    break
                has_entry = kernel32.Process32NextW(
                    snapshot, ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(snapshot)
    else:
        # 查询失败时不要误停扫描。
        game_running = False
    return should_scan_foreground(foreground_exe, game_running)


__all__ = ["should_scan_foreground", "league_game_is_foreground"]
