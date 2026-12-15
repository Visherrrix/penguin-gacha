# -*- coding: utf-8 -*-
"""Окно инвентаря и расчёт его положения на экране."""
from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from typing import Mapping

from .assets import ArtAssets
from .gacha import FISH_POOL, RARITY_TITLES

if sys.platform == "win32":
    from ctypes import wintypes

    class MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

INVENTORY_WIDTH = 520
INVENTORY_HEIGHT = 460
INVENTORY_GAP = 8

CARD_WIDTH = 113
CARD_HEIGHT = 152
GRID_MARGIN = 16
GRID_GAP = 12
GRID_COLUMNS = 4
GRID_TOP = 56

FONT = "Segoe UI"
INK = "#1B2430"
MUTED = "#5B6B82"
BLUE = "#1E30D3"
BLUE_DARK = "#16249E"
ICE_BG = "#EAF4FF"
CARD_BG = "#F3F8FE"
CARD_LINE = "#D9E4F2"
LOCKED_BG = "#F1F4F8"
LOCKED_LINE = "#DDE4EC"
LOCKED_TEXT = "#98A5B5"
WHITE = "#FFFFFF"


def inventory_position(main_rect, inv_size, work_area, gap: int = INVENTORY_GAP):
    """Вернуть (x, y) левого верхнего угла окна инвентаря.

    main_rect и work_area — (left, top, right, bottom) в координатах экрана;
    inv_size — (width, height).
    """
    main_left, main_top, main_right, main_bottom = main_rect
    work_left, work_top, work_right, work_bottom = work_area
    inv_w, inv_h = inv_size

    y = main_top
    if y + inv_h > work_bottom:
        y = work_bottom - inv_h
    if y < work_top:
        y = work_top

    right_x = main_right + gap
    left_x = main_left - gap - inv_w
    if right_x + inv_w <= work_right and right_x >= work_left:
        x = right_x
    elif left_x >= work_left and left_x + inv_w <= work_right:
        x = left_x
    else:
        space_right = max(0, work_right - main_right)
        space_left = max(0, main_left - work_left)
        if space_right >= space_left:
            x = work_right - inv_w
        else:
            x = work_left

    x = max(work_left, min(x, work_right - inv_w))
    y = max(work_top, min(y, work_bottom - inv_h))
    return int(round(x)), int(round(y))


def _get_user32():
    return ctypes.windll.user32


def work_area_for_window(window: tk.Misc) -> tuple[int, int, int, int]:
    """Рабочая область монитора окна без панели задач (WinAPI, с запасным вариантом)."""
    if sys.platform == "win32":
        try:
            user32 = _get_user32()
            user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
            user32.MonitorFromWindow.restype = wintypes.HANDLE
            user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
            user32.GetMonitorInfoW.restype = wintypes.BOOL

            frame = window.wm_frame()
            hwnd = int(frame, 16) if frame else window.winfo_id()
            monitor = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
            if monitor:
                info = MONITORINFO()
                info.cbSize = ctypes.sizeof(MONITORINFO)
                if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                    rect = info.rcWork
                    return (rect.left, rect.top, rect.right, rect.bottom)
        except Exception:
            pass
    return (0, 0, window.winfo_screenwidth(), window.winfo_screenheight())


def window_outer_rect(window: tk.Misc) -> tuple[int, int, int, int]:
    """Внешние границы окна с системной рамкой (WinAPI, с запасным вариантом)."""
    if sys.platform == "win32":
        try:
            user32 = _get_user32()
            user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
            user32.GetWindowRect.restype = wintypes.BOOL
            frame = window.wm_frame()
            hwnd = int(frame, 16) if frame else window.winfo_id()
            rect = wintypes.RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return (rect.left, rect.top, rect.right, rect.bottom)
        except Exception:
            pass
    x = window.winfo_rootx()
    y = window.winfo_rooty()
    return (x, y, x + window.winfo_width(), y + window.winfo_height())


def _round_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float,
                radius: float, **kwargs) -> int:
    points = [
        x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class InventoryWindow:
    """Окно инвентаря 520×460 с сеткой 4×2 и кнопками «Свернуть»/«Закрыть»."""

    def __init__(self, master: tk.Misc, art: ArtAssets) -> None:
        self.master = master
        self.art = art
        self._window: tk.Toplevel | None = None
        self._canvas: tk.Canvas | None = None
        self._cards: dict[str, dict[str, int]] = {}
        self.minimize_button: tk.Button | None = None
        self.close_button: tk.Button | None = None

    @property
    def window(self) -> tk.Toplevel | None:
        return self._window

    @property
    def canvas(self) -> tk.Canvas | None:
        return self._canvas

    @property
    def exists(self) -> bool:
        if self._window is None:
            return False
        try:
            return bool(self._window.winfo_exists())
        except tk.TclError:
            return False

    @property
    def visible(self) -> bool:
        if not self.exists:
            return False
        try:
            return self._window.state() == "normal"
        except tk.TclError:
            return False

    def _create(self) -> None:
        window = tk.Toplevel(self.master)
        window.title("Инвентарь")
        window.resizable(False, False)
        window.configure(bg=ICE_BG)
        window.transient(self.master)
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.geometry(f"{INVENTORY_WIDTH}x{INVENTORY_HEIGHT}")

        canvas = tk.Canvas(
            window, width=INVENTORY_WIDTH, height=INVENTORY_HEIGHT,
            bg=ICE_BG, highlightthickness=0,
        )
        canvas.pack(fill="both", expand=True)

        self._window = window
        self._canvas = canvas
        self._cards = {}
        self._build_widgets()

    def _build_widgets(self) -> None:
        canvas = self._canvas
        assert canvas is not None

        canvas.create_text(
            GRID_MARGIN, 12, text="Инвентарь", anchor="nw",
            font=(FONT, -20, "bold"), fill=INK, tags=("inventory_title",),
        )
        canvas.create_text(
            INVENTORY_WIDTH - GRID_MARGIN, 17, text="Всего круток: 0",
            anchor="ne", font=(FONT, -11), fill=MUTED,
            tags=("inventory_total",),
        )

        for index, species in enumerate(FISH_POOL):
            row, col = divmod(index, GRID_COLUMNS)
            x = GRID_MARGIN + col * (CARD_WIDTH + GRID_GAP)
            y = GRID_TOP + row * (CARD_HEIGHT + GRID_GAP)
            cx = x + CARD_WIDTH / 2

            card_item = _round_rect(
                canvas, x, y, x + CARD_WIDTH, y + CARD_HEIGHT, 12,
                fill=LOCKED_BG, outline=LOCKED_LINE, width=1,
                tags=("card", f"card_{species.id}"),
            )
            image_item = canvas.create_image(
                cx, y + 40, image=self.art.fish_small_gray[species.id],
                anchor="center", tags=("thumb", f"thumb_{species.id}"),
            )
            name_item = canvas.create_text(
                cx, y + 78, text=species.name, anchor="n", width=105,
                justify="center", font=(FONT, -11, "bold"), fill=LOCKED_TEXT,
                tags=("name", f"name_{species.id}"),
            )
            meta = f"{RARITY_TITLES[species.rarity]} · {species.weight}%"
            meta_item = canvas.create_text(
                cx, y + 112, text=meta, anchor="n", width=105,
                justify="center", font=(FONT, -9), fill=LOCKED_TEXT,
                tags=("meta", f"meta_{species.id}"),
            )
            count_item = canvas.create_text(
                cx, y + 132, text="×0", anchor="n",
                font=(FONT, -12, "bold"), fill=LOCKED_TEXT,
                tags=("count", f"count_{species.id}"),
            )
            self._cards[species.id] = {
                "card": card_item,
                "image": image_item,
                "name": name_item,
                "meta": meta_item,
                "count": count_item,
            }

        self.minimize_button = tk.Button(
            self._window, text="Свернуть", command=self.minimize,
            font=(FONT, -12, "bold"), bg="#E8F0FE", fg=BLUE,
            activebackground="#D6E4FD", activeforeground=BLUE_DARK,
            relief="flat", bd=0, highlightthickness=0, cursor="hand2",
            overrelief="flat",
        )
        self.close_button = tk.Button(
            self._window, text="Закрыть", command=self.close,
            font=(FONT, -12, "bold"), bg=BLUE, fg=WHITE,
            activebackground=BLUE_DARK, activeforeground=WHITE,
            relief="flat", bd=0, highlightthickness=0, cursor="hand2",
            overrelief="flat",
        )
        canvas.create_window(312, 419, window=self.minimize_button, width=120, height=34)
        canvas.create_window(444, 419, window=self.close_button, width=120, height=34)

    def update(self, counts: Mapping[str, int], total_rolls: int) -> None:
        if not self.exists or self._canvas is None:
            return
        canvas = self._canvas
        canvas.itemconfigure("inventory_total", text=f"Всего круток: {total_rolls}")
        for species in FISH_POOL:
            count = int(counts.get(species.id, 0))
            caught = count > 0
            items = self._cards[species.id]
            photo = self.art.small(species.id, caught)
            canvas.itemconfigure(items["image"], image=photo)
            canvas.itemconfigure(
                items["card"],
                fill=CARD_BG if caught else LOCKED_BG,
                outline=CARD_LINE if caught else LOCKED_LINE,
            )
            canvas.itemconfigure(
                items["name"], fill=INK if caught else LOCKED_TEXT,
            )
            canvas.itemconfigure(
                items["meta"], fill=MUTED if caught else LOCKED_TEXT,
            )
            canvas.itemconfigure(
                items["count"], text=f"×{count}",
                fill=BLUE if caught else LOCKED_TEXT,
            )

    def outer_size(self) -> tuple[int, int]:
        """Внешний размер окна с рамкой: клиент 520×460 плюс поля рамки главного окна."""
        extra_w = 0
        extra_h = 0
        try:
            client_w = self.master.winfo_width()
            client_h = self.master.winfo_height()
            if client_w > 1 and client_h > 1:
                outer = window_outer_rect(self.master)
                extra_w = max(0, (outer[2] - outer[0]) - client_w)
                extra_h = max(0, (outer[3] - outer[1]) - client_h)
        except (tk.TclError, OSError):
            pass
        return (INVENTORY_WIDTH + extra_w, INVENTORY_HEIGHT + extra_h)

    def reposition(self, main_rect, work_area) -> None:
        if not self.exists:
            return
        x, y = inventory_position(main_rect, self.outer_size(), work_area)
        self._window.geometry(f"{INVENTORY_WIDTH}x{INVENTORY_HEIGHT}+{x}+{y}")

    def open(self, counts: Mapping[str, int], total_rolls: int,
             main_rect, work_area) -> None:
        """Открыть новое окно сбоку от главного или показать существующее."""
        if not self.exists:
            self._create()
            assert self._window is not None
            self.update(counts, total_rolls)
            self.reposition(main_rect, work_area)
            self._window.deiconify()
            self._window.lift()
            try:
                self._window.focus_force()
            except tk.TclError:
                pass
            return
        self.show(counts, total_rolls)

    def show(self, counts: Mapping[str, int], total_rolls: int) -> None:
        """Показать существующее скрытое окно, сохранив его позицию."""
        if not self.exists:
            return
        self.update(counts, total_rolls)
        assert self._window is not None
        self._window.deiconify()
        self._window.lift()
        try:
            self._window.focus_force()
        except tk.TclError:
            pass

    def hide(self) -> None:
        if self.exists:
            try:
                self._window.withdraw()
            except tk.TclError:
                pass

    def minimize(self) -> None:
        self.hide()

    def close(self) -> None:
        window, self._window = self._window, None
        self._canvas = None
        self._cards = {}
        self.minimize_button = None
        self.close_button = None
        if window is not None:
            try:
                if window.winfo_exists():
                    window.destroy()
            except tk.TclError:
                pass
