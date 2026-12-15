# -*- coding: utf-8 -*-
"""Вспомогательные функции тестов окна.

Окна создаются невидимыми (alpha=0) и, если есть второй монитор, на нём,
чтобы тесты не мешали работе за основным экраном.
"""
from __future__ import annotations

import ctypes
import sys
import tkinter as tk


def _monitor_rects() -> list[tuple[int, int, int, int]]:
    if sys.platform != "win32":
        return []
    try:
        from ctypes import wintypes

        rects: list[tuple[int, int, int, int]] = []
        proc_type = ctypes.WINFUNCTYPE(
            ctypes.c_bool, wintypes.HMONITOR, wintypes.HDC,
            ctypes.POINTER(wintypes.RECT), wintypes.LPARAM,
        )

        def callback(hmonitor, hdc, lprect, lparam):
            rect = lprect.contents
            rects.append((rect.left, rect.top, rect.right, rect.bottom))
            return True

        user32 = ctypes.windll.user32
        user32.EnumDisplayMonitors(0, 0, proc_type(callback), 0)
        return rects
    except Exception:
        return []


def _choose_monitor(width: int, height: int) -> tuple[int, int, int, int]:
    rects = [r for r in _monitor_rects() if r[2] - r[0] >= width and r[3] - r[1] >= height]
    if rects:
        # Второй монитор предпочтительнее основного (обычно основной начинается с 0,0).
        secondary = [r for r in rects if r[0] != 0 or r[1] != 0]
        return (secondary or rects)[0]
    if sys.platform == "win32":
        try:
            user32 = ctypes.windll.user32
            return (0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))
        except Exception:
            pass
    return (0, 0, 1920, 1080)


def hidden_root(width: int = 800, height: int = 560,
                x_offset: int = 20, y_offset: int = 20) -> tk.Tk:
    """Создать невидимое, но отображённое окно Tk, по возможности на втором мониторе."""
    root = tk.Tk()
    left, top, _right, _bottom = _choose_monitor(width, height)
    root.geometry(f"{width}x{height}+{left + x_offset}+{top + y_offset}")
    root.attributes("-alpha", 0.0)
    root.update()
    return root


def hide_window(window: tk.Misc) -> None:
    try:
        window.attributes("-alpha", 0.0)
    except tk.TclError:
        pass
