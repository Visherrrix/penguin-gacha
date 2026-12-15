# -*- coding: utf-8 -*-
"""Шторка инвентаря внутри главного окна."""
from __future__ import annotations

import time
import tkinter as tk
from typing import Callable, Mapping

from .assets import ArtAssets
from .gacha import FISH_POOL, RARITY_TITLES

WINDOW_WIDTH = 800
WINDOW_HEIGHT = 560
DRAWER_ANIMATION_MS = 160
DRAWER_FRAME_MS = 16

CARD_WIDTH = 113
CARD_HEIGHT = 152
GRID_GAP = 12
GRID_COLUMNS = 4
GRID_WIDTH = GRID_COLUMNS * CARD_WIDTH + (GRID_COLUMNS - 1) * GRID_GAP
GRID_LEFT = (WINDOW_WIDTH - GRID_WIDTH) // 2
GRID_TOP = 92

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


def _round_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float,
                radius: float, **kwargs) -> int:
    points = [
        x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class InventoryDrawer:
    """Шторка 800×560 поверх главного окна с сеткой карточек 4×2."""

    def __init__(self, root: tk.Misc, art: ArtAssets, *,
                 animate: bool = True,
                 on_close: Callable[[], None] | None = None) -> None:
        self.root = root
        self.art = art
        self._animate = animate
        self._on_close = on_close
        self._canvas: tk.Canvas | None = None
        self._close_button: tk.Button | None = None
        self._cards: dict[str, dict[str, int]] = {}
        self._visible = False
        self._offset = float(WINDOW_WIDTH)
        self._after_id: str | None = None
        self._animation_started = 0.0

    @property
    def canvas(self) -> tk.Canvas | None:
        return self._canvas

    @property
    def close_button(self) -> tk.Button | None:
        return self._close_button

    @property
    def visible(self) -> bool:
        return self._visible and self._canvas is not None

    @property
    def offset(self) -> float:
        return self._offset

    def _create(self) -> None:
        canvas = tk.Canvas(
            self.root, width=WINDOW_WIDTH, height=WINDOW_HEIGHT,
            bg=ICE_BG, highlightthickness=0,
        )
        canvas.create_text(
            24, 16, text="Инвентарь", anchor="nw",
            font=(FONT, -22, "bold"), fill=INK, tags=("inventory_title",),
        )
        canvas.create_text(
            WINDOW_WIDTH - 24, 22, text="Всего круток: 0", anchor="ne",
            font=(FONT, -12), fill=MUTED, tags=("inventory_total",),
        )

        for index, species in enumerate(FISH_POOL):
            row, col = divmod(index, GRID_COLUMNS)
            x = GRID_LEFT + col * (CARD_WIDTH + GRID_GAP)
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

        button = tk.Button(
            canvas, text="Закрыть", command=self.close,
            font=(FONT, -13, "bold"), bg=BLUE, fg=WHITE,
            activebackground=BLUE_DARK, activeforeground=WHITE,
            relief="flat", bd=0, highlightthickness=0, cursor="hand2",
            overrelief="flat",
        )
        canvas.create_window(400, 486, window=button, width=150, height=42)
        self._canvas = canvas
        self._close_button = button

    def _place(self) -> None:
        if self._canvas is None:
            return
        self._canvas.place(
            x=int(round(self._offset)), y=0,
            width=WINDOW_WIDTH, height=WINDOW_HEIGHT,
        )
        # У Canvas метод lift/tkraise занят тегами, поэтому поднимаем окно Tk напрямую.
        self._canvas.tk.call("raise", self._canvas._w)

    def _cancel_after(self) -> None:
        if self._after_id is not None:
            token, self._after_id = self._after_id, None
            try:
                self.root.after_cancel(token)
            except tk.TclError:
                pass

    def open(self, counts: Mapping[str, int], total_rolls: int) -> None:
        if self._visible:
            self.update(counts, total_rolls)
            return
        if self._canvas is None:
            self._create()
        self.update(counts, total_rolls)
        self._visible = True
        self._cancel_after()
        if self._animate:
            self._offset = float(WINDOW_WIDTH)
            self._place()
            self._animation_started = time.monotonic()
            self._after_id = self.root.after(DRAWER_FRAME_MS, self._animate_step)
        else:
            self._offset = 0.0
            self._place()

    def _animate_step(self) -> None:
        self._after_id = None
        if not self._visible or self._canvas is None:
            return
        elapsed_ms = (time.monotonic() - self._animation_started) * 1000.0
        progress = min(1.0, elapsed_ms / DRAWER_ANIMATION_MS)
        self._offset = WINDOW_WIDTH * (1.0 - progress)
        self._place()
        if progress >= 1.0:
            self._offset = 0.0
            return
        self._after_id = self.root.after(DRAWER_FRAME_MS, self._animate_step)

    def update(self, counts: Mapping[str, int], total_rolls: int) -> None:
        if self._canvas is None:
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
            canvas.itemconfigure(items["name"], fill=INK if caught else LOCKED_TEXT)
            canvas.itemconfigure(items["meta"], fill=MUTED if caught else LOCKED_TEXT)
            canvas.itemconfigure(
                items["count"], text=f"×{count}",
                fill=BLUE if caught else LOCKED_TEXT,
            )

    def close(self) -> None:
        was_visible = self._visible
        self._cancel_after()
        if self._canvas is not None:
            self._canvas.place_forget()
        self._visible = False
        self._offset = float(WINDOW_WIDTH)
        if was_visible and self._on_close is not None:
            self._on_close()
