# -*- coding: utf-8 -*-
"""Окно мини-гачи: пингвин, анимация рыбы и панель улова."""
from __future__ import annotations

import random
import time
import tkinter as tk
from tkinter import messagebox

from .gacha import (
    RARITY_REACTIONS,
    RARITY_TITLES,
    FishSpecies,
    Gacha,
    Rarity,
)
from .storage import (
    SAVE_ERROR_MESSAGE,
    AutoSaver,
    SaveStore,
)

WINDOW_W = 800
WINDOW_H = 560
SCENE_W = 520

FISH_X = 260
FISH_START_Y = 88
FISH_END_Y = 372
AUTOSAVE_INTERVAL_MS = 3000

FONT = "Segoe UI"
INK = "#1B2430"
MUTED = "#5B6B82"
BLUE = "#1E30D3"
BLUE_DARK = "#16249E"
BLUE_DISABLED = "#A9B7E3"
ICE_BG = "#EAF4FF"
PANEL_BG = "#FFFFFF"
PANEL_LINE = "#C9DDF0"
CARD_BG = "#F3F8FE"
CARD_LINE = "#D9E4F2"
WHITE = "#FFFFFF"
PENGUIN_DARK = "#1B2430"
ORANGE = "#F59E0B"
ORANGE_DARK = "#C9790A"
CHEEK = "#F9C6D3"

# Цвета тела, контура и хвоста для каждого вида рыбы.
FISH_STYLES: dict[str, tuple[str, str, str]] = {
    "capelin": ("#A8C8DC", "#5E87A3", "#7FA8C4"),
    "anchovy": ("#BCD6E4", "#6C93AD", "#8FB6CC"),
    "herring": ("#8FB6CC", "#4F7891", "#6E9BB5"),
    "mackerel": ("#5DB7A8", "#2E7D72", "#3F9A8C"),
    "sprat": ("#6FB1C9", "#356C86", "#4E94AE"),
    "salmon": ("#F4978E", "#C35B52", "#E57C72"),
    "tuna": ("#4A78B5", "#274C7E", "#3A6299"),
    "goldfish": ("#FFC83D", "#C98A00", "#F2A922"),
}

SNOWFLAKES: tuple[tuple[int, int, int], ...] = (
    (34, 54, 3), (92, 112, 2), (148, 40, 3), (196, 150, 2),
    (44, 214, 2), (122, 286, 3), (410, 58, 3), (468, 142, 2),
    (430, 230, 2), (492, 300, 3), (76, 380, 2), (160, 408, 2),
    (382, 396, 2), (450, 428, 2), (330, 36, 2), (24, 140, 2),
    (480, 406, 2), (388, 170, 2),
)


def _mix(color_a: str, color_b: str, t: float) -> str:
    """Смешать два цвета #RRGGBB в заданной пропорции."""
    a = [int(color_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(color_b[i:i + 2], 16) for i in (1, 3, 5)]
    mixed = [round(x + (y - x) * t) for x, y in zip(a, b)]
    return "#" + "".join(f"{value:02X}" for value in mixed)


def _round_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float,
                radius: float, **kwargs) -> int:
    points = [
        x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class GachaApp:
    """Окно гачи. Вся логика выбора рыбы находится в gacha.py."""

    def __init__(self, root: tk.Tk, *, gacha: Gacha | None = None,
                 animate: bool = True, animation_ms: int = 600,
                 frame_ms: int = 33, store: SaveStore | None = None,
                 autosave_interval_ms: int = AUTOSAVE_INTERVAL_MS) -> None:
        self.root = root
        self.store = store if store is not None else SaveStore()
        self.gacha = gacha if gacha is not None else Gacha(rng=random.Random())
        load_result = self.store.load()
        if load_result.state is not None:
            self.gacha.restore(load_result.state)
        self._startup_warning = load_result.warning

        self._animate = animate
        self._animation_ms = animation_ms
        self._frame_ms = max(1, frame_ms)
        self._animation_running = False
        self._animation_started = 0.0
        self._animation_after_id: str | None = None
        self._fish_y = float(FISH_START_Y)
        self._pending_species: FishSpecies | None = None
        self._fish_tag = "dropped_fish"
        self._speech_tag = "speech"

        self._autosaver = AutoSaver(
            self._save_now,
            schedule=lambda delay_ms, callback: self.root.after(delay_ms, callback),
            cancel=lambda token: self.root.after_cancel(token),
            interval=autosave_interval_ms / 1000.0,
            on_error=self._on_save_error,
        )

        self._build_window()
        self._draw_scene()
        self._build_panel()
        self._build_button()
        self._render_collection()
        if self.gacha.last_species is not None:
            self._restore_last_result(self.gacha.last_species)
        else:
            self._show_empty_result()

        self.root.protocol("WM_DELETE_WINDOW", self.close)
        if self._startup_warning:
            messagebox.showwarning(
                "Сохранение", self._startup_warning, parent=self.root,
            )

    # -- сборка окна -----------------------------------------------------
    def _build_window(self) -> None:
        self.root.title("Пингвин и гача")
        self.root.geometry(f"{WINDOW_W}x{WINDOW_H}")
        self.root.resizable(False, False)
        self.root.configure(bg=ICE_BG)
        self.canvas = tk.Canvas(
            self.root, width=WINDOW_W, height=WINDOW_H,
            bg=ICE_BG, highlightthickness=0,
        )
        self.canvas.pack(fill="both", expand=True)

    def _draw_scene(self) -> None:
        canvas = self.canvas

        rows = 28
        step = WINDOW_H / rows
        for i in range(rows):
            color = _mix("#F7FBFF", "#D9ECFF", i / (rows - 1))
            canvas.create_rectangle(
                0, i * step, SCENE_W, (i + 1) * step + 1,
                fill=color, outline="",
            )

        for x, y, r in SNOWFLAKES:
            canvas.create_oval(x - r, y - r, x + r, y + r, fill=WHITE, outline="")

        canvas.create_oval(-90, 486, 360, 690, fill="#F8FCFF", outline="")
        canvas.create_oval(210, 500, 650, 720, fill="#EDF6FF", outline="")

        # Льдина.
        canvas.create_oval(96, 450, 424, 508, fill="#BFE3FA", outline="#8FC5EA", width=2)
        canvas.create_oval(140, 462, 382, 494, fill="#D9EFFD", outline="")

        self._draw_penguin()

    def _build_button(self) -> None:
        self.roll_button = tk.Button(
            self.root, text="Крутить гачу", command=self.roll,
            font=(FONT, -14, "bold"), bg=BLUE, fg=WHITE,
            activebackground=BLUE_DARK, activeforeground=WHITE,
            disabledforeground="#F2F5FF", relief="flat", bd=0,
            highlightthickness=0, cursor="hand2", overrelief="flat",
        )
        self.canvas.create_window(
            658, 500, window=self.roll_button, width=216, height=46,
        )

    def _draw_penguin(self) -> None:
        canvas = self.canvas

        # Ласты.
        canvas.create_polygon(
            206, 306, 178, 342, 186, 398, 214, 388, 220, 342,
            fill=PENGUIN_DARK, outline="", smooth=True,
        )
        canvas.create_polygon(
            314, 306, 342, 342, 334, 398, 306, 388, 300, 342,
            fill=PENGUIN_DARK, outline="", smooth=True,
        )

        # Лапы (позади тела).
        canvas.create_oval(218, 446, 260, 468, fill=ORANGE, outline=ORANGE_DARK, width=1)
        canvas.create_oval(260, 446, 302, 468, fill=ORANGE, outline=ORANGE_DARK, width=1)

        # Тело, живот и мордочка.
        canvas.create_oval(200, 240, 320, 458, fill=PENGUIN_DARK, outline="")
        canvas.create_oval(224, 288, 296, 448, fill=WHITE, outline="")
        canvas.create_oval(228, 264, 292, 326, fill=WHITE, outline="")

        # Глаза.
        canvas.create_oval(242, 287, 252, 297, fill=PENGUIN_DARK, outline="")
        canvas.create_oval(268, 287, 278, 297, fill=PENGUIN_DARK, outline="")
        canvas.create_oval(244, 289, 247, 292, fill=WHITE, outline="")
        canvas.create_oval(270, 289, 273, 292, fill=WHITE, outline="")

        # Клюв и щёки.
        canvas.create_polygon(
            246, 301, 274, 301, 260, 323,
            fill=ORANGE, outline=ORANGE_DARK, width=1,
        )
        canvas.create_oval(231, 310, 243, 319, fill=CHEEK, outline="")
        canvas.create_oval(277, 310, 289, 319, fill=CHEEK, outline="")

        # Шарф.
        canvas.create_polygon(
            292, 340, 310, 340, 320, 386, 302, 380,
            fill=BLUE, outline="",
        )
        _round_rect(canvas, 204, 325, 316, 344, 8, fill=BLUE, outline="")

    def _build_panel(self) -> None:
        canvas = self.canvas
        _round_rect(canvas, 532, 20, 784, 540, 22, fill=PANEL_BG, outline=PANEL_LINE, width=2)

        canvas.create_text(
            552, 38, text="Улов", anchor="nw",
            font=(FONT, -20, "bold"), fill=INK,
        )
        canvas.create_text(
            552, 68, text="Всего круток: 0", anchor="nw",
            font=(FONT, -11), fill=MUTED, tags=("total_rolls",),
        )

        _round_rect(canvas, 548, 96, 768, 176, 14, fill=CARD_BG, outline=CARD_LINE, width=1)
        canvas.create_text(
            562, 107, text="Последний улов", anchor="nw",
            font=(FONT, -10), fill=MUTED,
        )
        canvas.create_text(
            562, 127, text="Пока пусто", anchor="nw",
            font=(FONT, -15, "bold"), fill=INK, tags=("result_name",),
        )
        canvas.create_text(
            562, 153, text="Нажми «Крутить гачу»", anchor="nw",
            font=(FONT, -11), fill=MUTED, tags=("result_meta",),
        )

        y = 192
        for species in self.gacha.pool.species:
            canvas.create_text(
                552, y, text=species.name, anchor="nw",
                font=(FONT, -12), fill=INK,
            )
            canvas.create_text(
                764, y, text="0", anchor="ne",
                font=(FONT, -12, "bold"), fill=MUTED,
                tags=("count", f"count_{species.id}"),
            )
            y += 31

    # -- отображение -----------------------------------------------------
    def _show_empty_result(self) -> None:
        self.canvas.itemconfigure("result_name", text="Пока пусто")
        self.canvas.itemconfigure("result_meta", text="Нажми «Крутить гачу»")

    def _show_result_text(self, species: FishSpecies) -> None:
        chance = self.gacha.pool.chance_text(species)
        self.canvas.itemconfigure("result_name", text=species.name)
        self.canvas.itemconfigure(
            "result_meta",
            text=f"{RARITY_TITLES[species.rarity]} · {chance}",
        )

    def _restore_last_result(self, species: FishSpecies) -> None:
        self._fish_y = float(FISH_END_Y)
        self._draw_fish(species, y=FISH_END_Y)
        self._show_result_text(species)
        self._show_reaction(RARITY_REACTIONS[species.rarity])
        self._set_button_enabled(True)

    def _save_now(self) -> None:
        self.store.save(self.gacha.snapshot())

    def _on_save_error(self) -> None:
        messagebox.showwarning(
            "Сохранение", SAVE_ERROR_MESSAGE, parent=self.root,
        )

    def _cancel_animation_timer(self) -> None:
        if self._animation_after_id is not None:
            token, self._animation_after_id = self._animation_after_id, None
            try:
                self.root.after_cancel(token)
            except tk.TclError:
                pass

    def close(self) -> None:
        self._cancel_animation_timer()
        self._autosaver.flush()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _render_collection(self) -> None:
        collection = self.gacha.collection
        self.canvas.itemconfigure(
            "total_rolls", text=f"Всего круток: {collection.total_rolls}",
        )
        for species in self.gacha.pool.species:
            count = collection.count(species.id)
            self.canvas.itemconfigure(
                f"count_{species.id}", text=str(count),
                fill=BLUE if count > 0 else MUTED,
            )

    def _set_button_enabled(self, enabled: bool) -> None:
        if enabled:
            self.roll_button.configure(state=tk.NORMAL, bg=BLUE, cursor="hand2")
        else:
            self.roll_button.configure(state=tk.DISABLED, bg=BLUE_DISABLED, cursor="arrow")

    def _clear_result_visuals(self) -> None:
        self.canvas.delete(self._fish_tag)
        self.canvas.delete(self._speech_tag)

    def _draw_fish(self, species: FishSpecies, x: float = FISH_X,
                   y: float = FISH_START_Y) -> None:
        canvas = self.canvas
        tag = self._fish_tag
        body_color, outline_color, tail_color = FISH_STYLES.get(
            species.id, ("#A8C8DC", "#5E87A3", "#7FA8C4"),
        )
        light_color = _mix(body_color, WHITE, 0.45)

        # Плавник и хвост (позади тела).
        canvas.create_polygon(
            x - 8, y - 20, x + 4, y - 36, x + 14, y - 19,
            fill=tail_color, outline=outline_color, width=1, tags=tag,
        )
        canvas.create_polygon(
            x - 30, y, x - 62, y - 24, x - 50, y, x - 62, y + 24,
            fill=tail_color, outline=outline_color, width=2, tags=tag,
        )
        canvas.create_oval(
            x - 38, y - 22, x + 34, y + 22,
            fill=body_color, outline=outline_color, width=2, tags=tag,
        )
        canvas.create_oval(
            x - 18, y + 2, x + 20, y + 17,
            fill=light_color, outline="", tags=tag,
        )
        canvas.create_oval(
            x + 12, y - 11, x + 24, y + 1,
            fill=WHITE, outline=outline_color, width=1, tags=tag,
        )
        canvas.create_oval(
            x + 16, y - 7, x + 21, y - 2,
            fill=PENGUIN_DARK, outline="", tags=tag,
        )

        if species.rarity is Rarity.LEGENDARY:
            for dx, dy, r in ((-74, -22, 7), (56, -34, 6), (50, 24, 5)):
                self._draw_sparkle(x + dx, y + dy, r, tag)

    def _draw_sparkle(self, cx: float, cy: float, r: float, tag: str) -> None:
        k = 0.28 * r
        points = [
            cx, cy - r, cx + k, cy - k, cx + r, cy, cx + k, cy + k,
            cx, cy + r, cx - k, cy + k, cx - r, cy, cx - k, cy - k,
        ]
        self.canvas.create_polygon(points, fill="#FFD84D", outline="", tags=tag)

    def _show_reaction(self, text: str) -> None:
        canvas = self.canvas
        tag = self._speech_tag
        canvas.create_polygon(
            350, 184, 330, 212, 378, 184,
            fill=WHITE, outline=PANEL_LINE, width=2, tags=tag,
        )
        _round_rect(canvas, 326, 104, 510, 190, 16, fill=WHITE, outline=PANEL_LINE, width=2, tags=tag)
        canvas.create_text(
            418, 147, text=text, width=164, justify="center",
            font=(FONT, -12, "bold"), fill=INK, tags=(tag, "reaction"),
        )

    # -- крутка и анимация -----------------------------------------------
    def roll(self) -> None:
        if self._animation_running:
            return

        species = self.gacha.pull()
        self._clear_result_visuals()

        if not self._animate or self._animation_ms <= 0:
            self._fish_y = float(FISH_END_Y)
            self._draw_fish(species, y=FISH_END_Y)
            self._finish_roll(species)
            self._autosaver.notify_change()
            return

        self._fish_y = float(FISH_START_Y)
        self._draw_fish(species)
        self._pending_species = species
        self._animation_running = True
        self._set_button_enabled(False)
        self._animation_started = time.monotonic()
        self._animation_after_id = self.root.after(self._frame_ms, self._animate_step)
        self._autosaver.notify_change()

    def _animate_step(self) -> None:
        self._animation_after_id = None
        if not self._animation_running:
            return

        elapsed_ms = (time.monotonic() - self._animation_started) * 1000.0
        progress = min(1.0, elapsed_ms / max(1, self._animation_ms))
        target_y = FISH_START_Y + (FISH_END_Y - FISH_START_Y) * progress
        self.canvas.move(self._fish_tag, 0, target_y - self._fish_y)
        self._fish_y = target_y

        if progress >= 1.0:
            species = self._pending_species
            self._pending_species = None
            self._animation_running = False
            if species is not None:
                self._finish_roll(species)
            return

        self._animation_after_id = self.root.after(self._frame_ms, self._animate_step)

    def _finish_roll(self, species: FishSpecies) -> None:
        self._animation_running = False
        self._pending_species = None
        self._show_result_text(species)
        self._show_reaction(RARITY_REACTIONS[species.rarity])
        self._render_collection()
        self._set_button_enabled(True)


def main() -> None:
    root = tk.Tk()
    GachaApp(root)
    root.mainloop()
