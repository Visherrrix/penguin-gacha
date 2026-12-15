# -*- coding: utf-8 -*-
"""Окно мини-гачи: пингвин, картинки рыб, инвентарь и сохранение."""
from __future__ import annotations

import random
import time
import tkinter as tk
from tkinter import messagebox

from .assets import ArtAssetError, ArtAssets, load_assets
from .gacha import (
    RARITY_REACTIONS,
    RARITY_TITLES,
    FishSpecies,
    Gacha,
)
from .inventory import (
    InventoryWindow,
    window_outer_rect,
    work_area_for_window,
)
from .storage import (
    SAVE_ERROR_MESSAGE,
    AutoSaver,
    SaveStore,
)

WINDOW_W = 800
WINDOW_H = 560
SCENE_W = 560

PENGUIN_CENTER = (280, 292)
FISH_X = 280
FISH_START_Y = 92
FISH_END_Y = 356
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
INVENTORY_BG = "#E8F0FE"
INVENTORY_ACTIVE = "#D6E4FD"
INVENTORY_DISABLED_BG = "#DCE3EE"
INVENTORY_DISABLED_FG = "#98A5B5"

SNOWFLAKES: tuple[tuple[int, int, int], ...] = (
    (34, 54, 3), (92, 112, 2), (148, 40, 3), (196, 150, 2),
    (44, 214, 2), (122, 286, 3), (410, 58, 3), (468, 142, 2),
    (430, 230, 2), (492, 300, 3), (76, 380, 2), (160, 408, 2),
    (382, 396, 2), (450, 428, 2), (330, 36, 2), (24, 140, 2),
    (480, 406, 2), (388, 170, 2), (532, 90, 2), (518, 240, 2),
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
    """Главное окно гачи. Логика выбора рыбы находится в gacha.py."""

    def __init__(self, root: tk.Tk, *, gacha: Gacha | None = None,
                 animate: bool = True, animation_ms: int = 600,
                 frame_ms: int = 33, store: SaveStore | None = None,
                 autosave_interval_ms: int = AUTOSAVE_INTERVAL_MS,
                 art: ArtAssets | None = None) -> None:
        self.root = root
        self.art = art if art is not None else load_assets(root)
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
        self._last_main_xy: tuple[int, int] | None = None
        self._inventory_hidden_with_main = False
        self._inventory_needs_reposition = False

        self._inventory = InventoryWindow(self.root, self.art)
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
        self._build_buttons()
        self._render_collection()
        if self.gacha.last_species is not None:
            self._restore_last_result(self.gacha.last_species)
        else:
            self._show_empty_result()

        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind("<Configure>", self._on_main_configure, add="+")
        self.root.bind("<Unmap>", self._on_main_unmap, add="+")
        self.root.bind("<Map>", self._on_main_map, add="+")
        if self._startup_warning:
            self._show_warning("Сохранение", self._startup_warning)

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

        canvas.create_oval(-90, 480, 350, 700, fill="#F8FCFF", outline="")
        canvas.create_oval(200, 492, 560, 720, fill="#EDF6FF", outline="")

        # Льдина.
        canvas.create_oval(108, 404, 452, 466, fill="#BFE3FA", outline="#8FC5EA", width=2)
        canvas.create_oval(152, 414, 408, 452, fill="#D9EFFD", outline="")

        canvas.create_image(
            PENGUIN_CENTER[0], PENGUIN_CENTER[1],
            image=self.art.penguin, anchor="center", tags=("penguin",),
        )

    def _build_panel(self) -> None:
        canvas = self.canvas
        _round_rect(canvas, 572, 20, 786, 540, 22, fill=PANEL_BG, outline=PANEL_LINE, width=2)

        canvas.create_text(
            586, 90, text="Всего круток: 0", anchor="nw",
            font=(FONT, -11), fill=MUTED, tags=("total_rolls",),
        )

        _round_rect(canvas, 584, 114, 774, 200, 14, fill=CARD_BG, outline=CARD_LINE, width=1)
        canvas.create_text(
            598, 125, text="Последний улов", anchor="nw",
            font=(FONT, -10), fill=MUTED,
        )
        canvas.create_text(
            598, 145, text="Пока пусто", anchor="nw", width=162,
            font=(FONT, -15, "bold"), fill=INK, tags=("result_name",),
        )
        canvas.create_text(
            598, 171, text="Нажми «Поймать рыбу»", anchor="nw", width=162,
            font=(FONT, -11), fill=MUTED, tags=("result_meta",),
        )

    def _build_buttons(self) -> None:
        self.roll_button = tk.Button(
            self.root, text="Поймать рыбу", command=self.roll,
            font=(FONT, -14, "bold"), bg=BLUE, fg=WHITE,
            activebackground=BLUE_DARK, activeforeground=WHITE,
            disabledforeground="#F2F5FF", relief="flat", bd=0,
            highlightthickness=0, cursor="hand2", overrelief="flat",
        )
        self.canvas.create_window(
            280, 510, window=self.roll_button, width=216, height=46,
        )

        self.inventory_button = tk.Button(
            self.root, text="Инвентарь", command=self.open_inventory,
            font=(FONT, -13, "bold"), bg=INVENTORY_BG, fg=BLUE,
            activebackground=INVENTORY_ACTIVE, activeforeground=BLUE_DARK,
            disabledforeground=INVENTORY_DISABLED_FG, relief="flat", bd=0,
            highlightthickness=0, cursor="hand2", overrelief="flat",
        )
        self.canvas.create_window(
            679, 52, window=self.inventory_button, width=190, height=42,
        )

    # -- отображение -----------------------------------------------------
    def _show_empty_result(self) -> None:
        self.canvas.itemconfigure("result_name", text="Пока пусто")
        self.canvas.itemconfigure("result_meta", text="Нажми «Поймать рыбу»")

    def _show_result_text(self, species: FishSpecies) -> None:
        chance = self.gacha.pool.chance_text(species)
        self.canvas.itemconfigure("result_name", text=species.name)
        self.canvas.itemconfigure(
            "result_meta",
            text=f"{RARITY_TITLES[species.rarity]} · {chance}",
        )

    def _render_collection(self) -> None:
        collection = self.gacha.collection
        self.canvas.itemconfigure(
            "total_rolls", text=f"Всего круток: {collection.total_rolls}",
        )

    def _refresh_inventory(self) -> None:
        if self._inventory.exists:
            self._inventory.update(
                self.gacha.collection.counts(),
                self.gacha.collection.total_rolls,
            )

    def _clear_result_visuals(self) -> None:
        self.canvas.delete(self._fish_tag)
        self.canvas.delete(self._speech_tag)

    def _draw_fish(self, species: FishSpecies, x: float = FISH_X,
                   y: float = FISH_START_Y) -> None:
        self.canvas.delete(self._fish_tag)
        self.canvas.create_image(
            x, y, image=self.art.large(species.id),
            anchor="center", tags=(self._fish_tag,),
        )

    def _show_reaction(self, text: str) -> None:
        canvas = self.canvas
        tag = self._speech_tag
        canvas.create_polygon(
            372, 150, 350, 180, 400, 150,
            fill=WHITE, outline=PANEL_LINE, width=2, tags=tag,
        )
        _round_rect(
            canvas, 344, 66, 544, 156, 16,
            fill=WHITE, outline=PANEL_LINE, width=2, tags=tag,
        )
        canvas.create_text(
            444, 111, text=text, width=176, justify="center",
            font=(FONT, -12, "bold"), fill=INK, tags=(tag, "reaction"),
        )

    def _restore_last_result(self, species: FishSpecies) -> None:
        self._fish_y = float(FISH_END_Y)
        self._draw_fish(species, y=FISH_END_Y)
        self._show_result_text(species)
        self._show_reaction(RARITY_REACTIONS[species.rarity])
        self._set_buttons_enabled(True)

    # -- кнопки, инвентарь и сохранение ----------------------------------
    def _set_buttons_enabled(self, enabled: bool) -> None:
        if enabled:
            self.roll_button.configure(state=tk.NORMAL, bg=BLUE, cursor="hand2")
            self.inventory_button.configure(
                state=tk.NORMAL, bg=INVENTORY_BG, fg=BLUE, cursor="hand2",
            )
        else:
            self.roll_button.configure(state=tk.DISABLED, bg=BLUE_DISABLED, cursor="arrow")
            self.inventory_button.configure(
                state=tk.DISABLED, bg=INVENTORY_DISABLED_BG,
                fg=INVENTORY_DISABLED_FG, cursor="arrow",
            )

    def _main_rect(self) -> tuple[int, int, int, int]:
        return window_outer_rect(self.root)

    def open_inventory(self) -> None:
        if self._animation_running:
            return
        self._inventory_hidden_with_main = False
        main_rect = self._main_rect()
        work_area = work_area_for_window(self.root)
        if self._inventory.exists and self._inventory_needs_reposition:
            self._inventory.reposition(main_rect, work_area)
        self._inventory_needs_reposition = False
        self._inventory.open(
            self.gacha.collection.counts(),
            self.gacha.collection.total_rolls,
            main_rect,
            work_area,
        )

    def _on_main_configure(self, event) -> None:
        if event.widget is not self.root:
            return
        position = (self.root.winfo_rootx(), self.root.winfo_rooty())
        if position == self._last_main_xy:
            return
        self._last_main_xy = position
        if self._inventory.exists:
            if self._inventory.visible:
                self._inventory.reposition(self._main_rect(), work_area_for_window(self.root))
            else:
                self._inventory_needs_reposition = True

    def _on_main_unmap(self, event) -> None:
        if event.widget is not self.root:
            return
        if self._inventory.exists and self._inventory.visible:
            self._inventory.hide()
            self._inventory_hidden_with_main = True

    def _on_main_map(self, event) -> None:
        if event.widget is not self.root:
            return
        if self._inventory_hidden_with_main:
            self._inventory_hidden_with_main = False
            if self._inventory.exists:
                if self._inventory_needs_reposition:
                    self._inventory.reposition(
                        self._main_rect(), work_area_for_window(self.root),
                    )
                    self._inventory_needs_reposition = False
                self._inventory.show(
                    self.gacha.collection.counts(),
                    self.gacha.collection.total_rolls,
                )

    def _show_warning(self, title: str, message: str) -> None:
        inventory = self._inventory
        hide_inventory = inventory.exists and inventory.visible
        if hide_inventory:
            inventory.hide()
        try:
            messagebox.showwarning(title, message, parent=self.root)
        finally:
            if hide_inventory and inventory.exists:
                inventory.show(
                    self.gacha.collection.counts(),
                    self.gacha.collection.total_rolls,
                )

    def _save_now(self) -> None:
        self.store.save(self.gacha.snapshot())

    def _on_save_error(self) -> None:
        self._show_warning("Сохранение", SAVE_ERROR_MESSAGE)

    def _cancel_animation_timer(self) -> None:
        if self._animation_after_id is not None:
            token, self._animation_after_id = self._animation_after_id, None
            try:
                self.root.after_cancel(token)
            except tk.TclError:
                pass

    def close(self) -> None:
        self._cancel_animation_timer()
        self._inventory.close()
        self._inventory_hidden_with_main = False
        self._autosaver.flush()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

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
        self._set_buttons_enabled(False)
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
        self._refresh_inventory()
        self._set_buttons_enabled(True)


def main() -> int:
    root = tk.Tk()
    root.withdraw()
    try:
        art = load_assets(root)
    except ArtAssetError as exc:
        messagebox.showerror("Ошибка картинок", str(exc), parent=root)
        try:
            root.destroy()
        except tk.TclError:
            pass
        return 1
    root.deiconify()
    GachaApp(root, art=art)
    root.mainloop()
    return 0
