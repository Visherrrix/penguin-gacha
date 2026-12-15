# -*- coding: utf-8 -*-
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from penguin_gacha.assets import ArtAssetError, load_assets
from penguin_gacha.gacha import FISH_POOL, Gacha, GameState
from penguin_gacha.inventory import (
    INVENTORY_HEIGHT,
    INVENTORY_WIDTH,
    inventory_position,
    work_area_for_window,
)
from penguin_gacha.storage import (
    CORRUPT_WARNING,
    SAVE_ERROR_MESSAGE,
    SaveStore,
)
from penguin_gacha.ui import (
    AUTOSAVE_INTERVAL_MS,
    FISH_END_Y,
    GachaApp,
    main,
)
from tests._gui import hidden_root, hide_window


class FixedRng:
    def __init__(self, *values: float) -> None:
        self._values = iter(values)

    def random(self) -> float:
        return next(self._values)


def zero_counts() -> dict[str, int]:
    return {species.id: 0 for species in FISH_POOL}


class UiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp_dir = Path(self._tmp.name)
        self.save_path = self.tmp_dir / "saves" / "save.json"
        self.store = SaveStore(self.save_path)
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self._destroy)
        self.art = load_assets(self.root)

    def _destroy(self) -> None:
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _make_app(self, *values: float, animate: bool = False,
                  gacha: Gacha | None = None, store: SaveStore | None = None,
                  **kwargs) -> GachaApp:
        if gacha is None:
            gacha = Gacha(FixedRng(*values))
        app = GachaApp(
            self.root, gacha=gacha,
            store=store if store is not None else self.store,
            animate=animate, art=self.art, **kwargs,
        )
        self.root.update_idletasks()
        return app

    def _text(self, canvas: tk.Canvas, tag: str) -> str:
        items = canvas.find_withtag(tag)
        self.assertTrue(items, msg=f"Нет элемента с тегом {tag}")
        return str(canvas.itemcget(items[0], "text"))

    def _fish_image_name(self, canvas: tk.Canvas) -> str:
        items = canvas.find_withtag("dropped_fish")
        self.assertTrue(items)
        self.assertEqual(canvas.type(items[0]), "image")
        return str(canvas.itemcget(items[0], "image"))

    def _wait_until_normal(self, app: GachaApp, timeout: float = 3.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and str(app.roll_button.cget("state")) != "normal":
            self.root.update()
            time.sleep(0.005)
        self.root.update()

    def test_initial_state_and_main_screen_layout(self):
        app = self._make_app(0.0)
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 0")
        self.assertEqual(self._text(app.canvas, "result_name"), "Пока пусто")
        self.assertEqual(
            self._text(app.canvas, "result_meta"), "Нажми «Поймать рыбу»",
        )
        self.assertEqual(app.roll_button.cget("text"), "Поймать рыбу")
        self.assertEqual(app.inventory_button.cget("text"), "Инвентарь")
        self.assertTrue(app.canvas.find_withtag("penguin"))
        self.assertEqual(app.canvas.find_withtag("speech"), ())
        self.assertEqual(app.canvas.find_withtag("dropped_fish"), ())
        # Постоянного списка видов на главном экране нет.
        self.assertEqual(app.canvas.find_withtag("count_capelin"), ())
        self.assertEqual(app.canvas.find_withtag("count_goldfish"), ())
        self.assertEqual(str(app.roll_button.cget("state")), "normal")
        self.assertEqual(str(app.inventory_button.cget("state")), "normal")
        self.assertFalse(self.save_path.exists())
        self.assertFalse(self.save_path.parent.exists())
        self.assertFalse(app._inventory.exists)

    def test_roll_updates_result_collection_and_reaction(self):
        app = self._make_app(0.97, 0.25, 0.0)

        app.roll_button.invoke()
        self.root.update_idletasks()
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 1")
        self.assertEqual(self._text(app.canvas, "result_name"), "Золотая рыбка")
        self.assertEqual(self._text(app.canvas, "result_meta"), "легендарная · 3%")
        self.assertEqual(self._text(app.canvas, "reaction"), "Золотая рыбка! Удача!")
        self.assertEqual(self._fish_image_name(app.canvas), str(self.art.fish_large["goldfish"]))
        self.assertEqual(app.gacha.collection.count("goldfish"), 1)
        self.assertEqual(app.gacha.collection.count("capelin"), 0)
        self.assertEqual(str(app.roll_button.cget("state")), "normal")
        self.assertEqual(str(app.inventory_button.cget("state")), "normal")

        app.roll_button.invoke()
        self.root.update_idletasks()
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 2")
        self.assertEqual(self._text(app.canvas, "result_name"), "Хамса")
        self.assertEqual(self._text(app.canvas, "result_meta"), "обычная · 20%")
        self.assertEqual(self._text(app.canvas, "reaction"), "Ням!")
        self.assertEqual(self._fish_image_name(app.canvas), str(self.art.fish_large["anchovy"]))
        self.assertEqual(app.gacha.collection.count("anchovy"), 1)
        self.assertEqual(app.gacha.collection.count("goldfish"), 1)

        app.roll_button.invoke()
        self.root.update_idletasks()
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 3")
        self.assertEqual(self._text(app.canvas, "result_name"), "Мойва")
        self.assertEqual(app.gacha.collection.count("capelin"), 1)
        self.assertEqual(sum(app.gacha.collection.counts().values()), 3)

    def test_repeated_species_counter_accumulates(self):
        app = self._make_app(0.0, 0.0, 0.0)
        for expected in (1, 2, 3):
            app.roll_button.invoke()
            self.assertEqual(app.gacha.collection.count("capelin"), expected)
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 3")
        self.assertEqual(self._text(app.canvas, "result_name"), "Мойва")

    def test_default_animation_moves_fish_and_delays_reaction(self):
        app = self._make_app(0.0, animate=True)
        started = time.monotonic()
        app.roll_button.invoke()

        self.assertEqual(str(app.roll_button.cget("state")), "disabled")
        self.assertEqual(str(app.inventory_button.cget("state")), "disabled")
        self.assertEqual(app.canvas.find_withtag("reaction"), ())
        start_bbox = app.canvas.bbox("dropped_fish")
        self.assertIsNotNone(start_bbox)
        self.assertLess(start_bbox[1], 100)
        self.assertEqual(self._fish_image_name(app.canvas), str(self.art.fish_large["capelin"]))

        app.roll()  # прямой повторный вызов во время анимации игнорируется
        app.open_inventory()  # инвентарь во время анимации не открывается
        self.assertFalse(app._inventory.exists)

        saw_waiting_frame = False
        deadline = started + 3.0
        while time.monotonic() < deadline and str(app.roll_button.cget("state")) != "normal":
            self.root.update()
            if str(app.roll_button.cget("state")) == "disabled":
                self.assertEqual(app.canvas.find_withtag("reaction"), ())
                self.assertEqual(str(app.inventory_button.cget("state")), "disabled")
                saw_waiting_frame = True
            time.sleep(0.005)
        elapsed = time.monotonic() - started
        self.root.update_idletasks()

        self.assertTrue(saw_waiting_frame)
        self.assertEqual(str(app.roll_button.cget("state")), "normal")
        self.assertEqual(str(app.inventory_button.cget("state")), "normal")
        self.assertGreaterEqual(elapsed, 0.45)
        self.assertLess(elapsed, 1.6)
        self.assertEqual(self._text(app.canvas, "reaction"), "Ням!")
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 1")

        end_bbox = app.canvas.bbox("dropped_fish")
        self.assertIsNotNone(end_bbox)
        self.assertGreater(end_bbox[3], FISH_END_Y)
        self.assertLess(end_bbox[3], FISH_END_Y + 60)
        self.assertGreater(end_bbox[1], start_bbox[1] + 200)

    def test_new_roll_replaces_previous_fish(self):
        app = self._make_app(0.0, 0.0)
        app.roll()
        first_count = len(app.canvas.find_withtag("dropped_fish"))
        self.assertEqual(first_count, 1)
        app.roll()
        self.assertEqual(len(app.canvas.find_withtag("dropped_fish")), 1)
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 2")

    def test_instant_roll_places_fish_at_end(self):
        app = self._make_app(0.0, animate=False)
        app.roll()
        bbox = app.canvas.bbox("dropped_fish")
        self.assertIsNotNone(bbox)
        self.assertGreater(bbox[3], FISH_END_Y)
        self.assertLess(bbox[3], FISH_END_Y + 60)
        self.assertEqual(self._fish_image_name(app.canvas), str(self.art.fish_large["capelin"]))

    def test_animation_disables_buttons_then_enables(self):
        app = self._make_app(0.97, animate=True, animation_ms=60, frame_ms=10)

        app.roll_button.invoke()
        self.assertEqual(str(app.roll_button.cget("state")), "disabled")
        self.assertEqual(str(app.inventory_button.cget("state")), "disabled")
        app.roll_button.invoke()  # клик во время анимации игнорируется

        self._wait_until_normal(app)

        self.assertEqual(str(app.roll_button.cget("state")), "normal")
        self.assertEqual(str(app.inventory_button.cget("state")), "normal")
        self.assertEqual(self._text(app.canvas, "result_name"), "Золотая рыбка")
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 1")
        self.assertEqual(self._text(app.canvas, "reaction"), "Золотая рыбка! Удача!")
        self.assertEqual(self._fish_image_name(app.canvas), str(self.art.fish_large["goldfish"]))
        bbox = app.canvas.bbox("dropped_fish")
        self.assertIsNotNone(bbox)
        self.assertGreater(bbox[3], FISH_END_Y - 10)

    def test_click_after_animation_adds_second_fish(self):
        app = self._make_app(0.0, 0.97, animate=True, animation_ms=40, frame_ms=10)

        for expected_rolls in (1, 2):
            app.roll_button.invoke()
            self._wait_until_normal(app)
            self.assertEqual(
                self._text(app.canvas, "total_rolls"),
                f"Всего круток: {expected_rolls}",
            )

        self.assertEqual(app.gacha.collection.count("capelin"), 1)
        self.assertEqual(app.gacha.collection.count("goldfish"), 1)
        self.assertEqual(self._text(app.canvas, "reaction"), "Золотая рыбка! Удача!")
        self.assertEqual(self._fish_image_name(app.canvas), str(self.art.fish_large["goldfish"]))

    def test_inventory_opens_by_button_updates_on_roll_and_stays_single(self):
        app = self._make_app(0.0, 0.0, 0.0)
        self.assertFalse(app._inventory.exists)

        app.inventory_button.invoke()
        self.root.update_idletasks()
        inventory = app._inventory
        self.assertTrue(inventory.exists)
        window = inventory.window
        self.assertEqual(window.title(), "Инвентарь")
        self.assertEqual(self._text(inventory.canvas, "inventory_title"), "Инвентарь")
        self.assertEqual(self._text(inventory.canvas, "inventory_total"), "Всего круток: 0")
        self.assertEqual(self._text(inventory.canvas, "count_capelin"), "×0")
        self.assertEqual(inventory.canvas.itemcget("thumb_capelin", "image"),
                         str(self.art.fish_small_gray["capelin"]))

        app.inventory_button.invoke()  # повторное нажатие не создаёт второе окно
        self.root.update_idletasks()
        self.assertIs(app._inventory.window, window)

        app.roll_button.invoke()
        self.root.update_idletasks()
        self.assertEqual(self._text(inventory.canvas, "inventory_total"), "Всего круток: 1")
        self.assertEqual(self._text(inventory.canvas, "count_capelin"), "×1")
        self.assertEqual(inventory.canvas.itemcget("thumb_capelin", "image"),
                         str(self.art.fish_small["capelin"]))

        app.roll_button.invoke()
        app.roll_button.invoke()
        self.root.update_idletasks()
        self.assertEqual(self._text(inventory.canvas, "inventory_total"), "Всего круток: 3")
        self.assertEqual(self._text(inventory.canvas, "count_capelin"), "×3")

    def test_restores_saved_progress_and_last_fish_without_animation(self):
        counts = zero_counts()
        counts.update(capelin=4, goldfish=1)
        state = GameState(total_rolls=5, counts=counts, last_fish="goldfish")
        self.store.save(state)
        saved_text = self.save_path.read_text(encoding="utf-8")

        with mock.patch.object(
            self.store, "save", wraps=self.store.save,
        ) as save_mock:
            app = self._make_app(0.0, animate=True)
        save_mock.assert_not_called()

        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 5")
        self.assertEqual(self._text(app.canvas, "result_name"), "Золотая рыбка")
        self.assertEqual(self._text(app.canvas, "result_meta"), "легендарная · 3%")
        self.assertEqual(self._text(app.canvas, "reaction"), "Золотая рыбка! Удача!")
        self.assertEqual(str(app.roll_button.cget("state")), "normal")
        self.assertEqual(str(app.inventory_button.cget("state")), "normal")
        self.assertEqual(self._fish_image_name(app.canvas), str(self.art.fish_large["goldfish"]))

        bbox = app.canvas.bbox("dropped_fish")
        self.assertIsNotNone(bbox)
        self.assertGreater(bbox[3], FISH_END_Y)
        self.assertLess(bbox[3], FISH_END_Y + 60)
        self.assertEqual(self.save_path.read_text(encoding="utf-8"), saved_text)

        app.inventory_button.invoke()
        self.root.update_idletasks()
        inventory = app._inventory
        self.assertEqual(self._text(inventory.canvas, "inventory_total"), "Всего круток: 5")
        self.assertEqual(self._text(inventory.canvas, "count_capelin"), "×4")
        self.assertEqual(self._text(inventory.canvas, "count_goldfish"), "×1")
        self.assertEqual(self._text(inventory.canvas, "count_tuna"), "×0")

    def test_restores_empty_save_as_fresh_state(self):
        self.store.save(GameState(total_rolls=0, counts=zero_counts(), last_fish=None))
        saved_text = self.save_path.read_text(encoding="utf-8")

        app = self._make_app(0.0)

        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 0")
        self.assertEqual(self._text(app.canvas, "result_name"), "Пока пусто")
        self.assertEqual(app.canvas.find_withtag("dropped_fish"), ())
        self.assertEqual(app.canvas.find_withtag("speech"), ())
        self.assertEqual(self.save_path.read_text(encoding="utf-8"), saved_text)

    def test_rolls_save_immediately_and_idle_timer_saves_pending(self):
        app = self._make_app(0.97, 0.97, autosave_interval_ms=120)

        app.roll_button.invoke()
        saved = self.store.load().state
        self.assertIsNotNone(saved)
        self.assertEqual(saved.total_rolls, 1)
        self.assertEqual(saved.counts["goldfish"], 1)
        self.assertEqual(saved.counts["capelin"], 0)
        self.assertEqual(saved.last_fish, "goldfish")

        app.roll_button.invoke()
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 2")

        deadline = time.monotonic() + 2.0
        saved = None
        while time.monotonic() < deadline:
            self.root.update()
            saved = self.store.load().state
            if saved is not None and saved.total_rolls == 2:
                break
            time.sleep(0.005)
        self.root.update()

        self.assertIsNotNone(saved)
        self.assertEqual(saved.total_rolls, 2)
        self.assertEqual(saved.counts["goldfish"], 2)
        self.assertEqual(saved.last_fish, "goldfish")

    def test_close_flushes_pending_changes_immediately(self):
        app = self._make_app(0.0, 0.97, autosave_interval_ms=10000)

        app.roll_button.invoke()
        self.assertEqual(self.store.load().state.total_rolls, 1)

        app.roll_button.invoke()
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 2")
        self.assertEqual(self.store.load().state.total_rolls, 1)

        app.close()

        saved = self.store.load().state
        self.assertEqual(saved.total_rolls, 2)
        self.assertEqual(saved.counts["capelin"], 1)
        self.assertEqual(saved.counts["goldfish"], 1)
        self.assertEqual(saved.last_fish, "goldfish")
        with self.assertRaises(tk.TclError):
            self.root.winfo_exists()

    def test_window_close_protocol_flushes_pending_changes(self):
        app = self._make_app(0.0, 0.97, autosave_interval_ms=10000)
        app.roll_button.invoke()
        app.roll_button.invoke()
        self.assertEqual(self.store.load().state.total_rolls, 1)

        handler = self.root.protocol("WM_DELETE_WINDOW")
        self.assertTrue(handler)
        self.root.tk.call(handler)

        saved = self.store.load().state
        self.assertEqual(saved.total_rolls, 2)
        self.assertEqual(saved.last_fish, "goldfish")
        with self.assertRaises(tk.TclError):
            self.root.winfo_exists()

    def test_animated_roll_saves_and_close_during_animation_flushes(self):
        app = self._make_app(
            0.97, 0.0, animate=True, animation_ms=200, frame_ms=10,
            autosave_interval_ms=10000,
        )

        app.roll_button.invoke()
        saved = self.store.load().state
        self.assertIsNotNone(saved)
        self.assertEqual(saved.total_rolls, 1)
        self.assertEqual(saved.last_fish, "goldfish")

        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and str(app.roll_button.cget("state")) != "normal":
            self.root.update()
            time.sleep(0.005)
        self.root.update()
        self.assertEqual(str(app.roll_button.cget("state")), "normal")

        app.roll_button.invoke()  # вторая крутка, анимация ещё идёт
        self.assertEqual(str(app.roll_button.cget("state")), "disabled")
        self.assertEqual(self.store.load().state.total_rolls, 1)

        app.close()

        saved = self.store.load().state
        self.assertEqual(saved.total_rolls, 2)
        self.assertEqual(saved.last_fish, "capelin")
        self.assertEqual(saved.counts["goldfish"], 1)
        self.assertEqual(saved.counts["capelin"], 1)

    def test_close_cancels_pending_animation_timer(self):
        app = self._make_app(
            0.0, animate=True, animation_ms=500, frame_ms=20,
            autosave_interval_ms=10000,
        )
        app.roll_button.invoke()
        pending = app._animation_after_id
        self.assertIsNotNone(pending)

        with mock.patch.object(
            self.root, "after_cancel", wraps=self.root.after_cancel,
        ) as cancel_mock:
            app.close()

        cancel_mock.assert_called_once_with(pending)

    def test_default_autosave_interval_is_three_seconds(self):
        self.assertEqual(AUTOSAVE_INTERVAL_MS, 3000)
        app = self._make_app(0.0)
        self.assertEqual(app._autosaver._interval, 3.0)

    def test_close_inventory_during_animation_is_safe(self):
        app = self._make_app(0.97, animate=True, animation_ms=40, frame_ms=10)
        app.inventory_button.invoke()
        inventory = app._inventory
        self.assertTrue(inventory.exists)

        app.roll_button.invoke()
        self.assertEqual(str(app.roll_button.cget("state")), "disabled")
        inventory.close_button.invoke()
        self.assertFalse(inventory.exists)

        self._wait_until_normal(app)
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 1")
        self.assertEqual(self._text(app.canvas, "reaction"), "Золотая рыбка! Удача!")
        self.assertFalse(inventory.exists)

    def test_minimized_inventory_updates_after_animation_and_restore(self):
        app = self._make_app(0.0, animate=True, animation_ms=40, frame_ms=10)
        app.inventory_button.invoke()
        inventory = app._inventory
        inventory.minimize_button.invoke()

        app.roll_button.invoke()
        self._wait_until_normal(app)

        app.inventory_button.invoke()
        self.root.update_idletasks()
        self.assertTrue(inventory.exists)
        self.assertEqual(self._text(inventory.canvas, "inventory_total"), "Всего круток: 1")
        self.assertEqual(self._text(inventory.canvas, "count_capelin"), "×1")
        self.assertEqual(inventory.canvas.itemcget("thumb_capelin", "image"),
                         str(self.art.fish_small["capelin"]))

    def test_close_without_changes_creates_no_save(self):
        app = self._make_app(0.0)
        app.close()
        self.assertFalse(self.save_path.exists())
        self.assertFalse(self.save_path.parent.exists())

    def test_corrupt_save_warns_and_starts_fresh(self):
        self.save_path.parent.mkdir(parents=True, exist_ok=True)
        self.save_path.write_text("{broken", encoding="utf-8")

        with mock.patch("penguin_gacha.ui.messagebox.showwarning") as warn:
            app = self._make_app(0.0)

        warn.assert_called_once_with("Сохранение", CORRUPT_WARNING, parent=app.root)
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 0")
        self.assertEqual(self._text(app.canvas, "result_name"), "Пока пусто")
        self.assertEqual(app.canvas.find_withtag("dropped_fish"), ())
        self.assertEqual(app.canvas.find_withtag("speech"), ())
        self.assertEqual(str(app.roll_button.cget("state")), "normal")
        self.assertFalse(self.save_path.exists())
        backups = list(self.save_path.parent.glob("save.json.bak-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), "{broken")

    def test_save_error_warns_once_and_game_continues(self):
        with mock.patch.object(
            self.store, "save", side_effect=OSError("disk"),
        ) as save_mock, mock.patch(
            "penguin_gacha.ui.messagebox.showwarning",
        ) as warn:
            app = self._make_app(0.0, 0.97, autosave_interval_ms=10000)

            app.roll_button.invoke()
            self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 1")
            self.assertEqual(self._text(app.canvas, "result_name"), "Мойва")
            self.assertEqual(str(app.roll_button.cget("state")), "normal")
            warn.assert_called_once_with(
                "Сохранение", SAVE_ERROR_MESSAGE, parent=app.root,
            )
            self.assertEqual(save_mock.call_count, 1)
            self.assertFalse(self.save_path.exists())

            app.roll_button.invoke()
            self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 2")
            self.assertEqual(save_mock.call_count, 1)

            app.close()
            self.assertEqual(save_mock.call_count, 2)
            self.assertEqual(warn.call_count, 1)

    def test_success_after_error_allows_new_warning(self):
        original_save = self.store.save
        failing = {"on": True}

        def flaky_save(state):
            if failing["on"]:
                raise OSError("disk")
            return original_save(state)

        with mock.patch.object(
            self.store, "save", side_effect=flaky_save,
        ) as save_mock, mock.patch(
            "penguin_gacha.ui.messagebox.showwarning",
        ) as warn:
            app = self._make_app(
                0.0, 0.0, 0.0, autosave_interval_ms=50,
            )

            app.roll_button.invoke()  # ошибка -> окно
            self.assertEqual(warn.call_count, 1)
            self.assertTrue(app._autosaver.dirty)

            failing["on"] = False
            time.sleep(0.06)
            app.roll_button.invoke()  # успешная запись после паузы
            self.assertFalse(app._autosaver.dirty)
            self.assertEqual(save_mock.call_count, 2)
            self.assertEqual(warn.call_count, 1)

            failing["on"] = True
            time.sleep(0.06)
            app.roll_button.invoke()  # новая серия ошибок -> новое окно
            self.assertEqual(save_mock.call_count, 3)
            self.assertEqual(warn.call_count, 2)
            self.assertTrue(app._autosaver.dirty)


class MappedUiTests(unittest.TestCase):
    """Тесты видимого окна инвентаря: окна скрыты (alpha=0) и на втором мониторе."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.save_path = Path(self._tmp.name) / "saves" / "save.json"
        self.store = SaveStore(self.save_path)
        self.root = hidden_root()
        self.addCleanup(self._destroy)
        self.art = load_assets(self.root)
        self.app = GachaApp(
            self.root, gacha=Gacha(FixedRng(0.0, 0.97, 0.25)),
            store=self.store, animate=False, art=self.art,
        )
        self.root.update()

    def _destroy(self) -> None:
        try:
            self.app.close()
        except Exception:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _open_inventory(self):
        self.app.inventory_button.invoke()
        window = self.app._inventory.window
        hide_window(window)
        self.root.update()
        return window

    def _text(self, tag):
        canvas = self.app._inventory.canvas
        items = canvas.find_withtag(tag)
        self.assertTrue(items)
        return str(canvas.itemcget(items[0], "text"))

    def test_inventory_opens_minimizes_restores_and_closes(self):
        app = self.app
        self.assertFalse(app._inventory.exists)

        window = self._open_inventory()
        inventory = app._inventory
        self.assertTrue(inventory.visible)
        self.assertEqual(window.title(), "Инвентарь")
        self.assertEqual(
            tuple(bool(v) for v in window.resizable()), (False, False),
        )
        self.assertFalse(bool(window.wm_overrideredirect()))

        app.inventory_button.invoke()  # повторное нажатие: то же окно
        hide_window(window)
        self.root.update()
        self.assertIs(inventory.window, window)
        self.assertEqual(
            len([w for w in app.root.winfo_children() if isinstance(w, tk.Toplevel)]),
            1,
        )

        inventory.minimize_button.invoke()
        self.root.update()
        self.assertTrue(inventory.exists)
        self.assertFalse(inventory.visible)
        self.assertEqual(window.state(), "withdrawn")

        app.inventory_button.invoke()
        hide_window(window)
        self.root.update()
        self.assertIs(inventory.window, window)
        self.assertTrue(inventory.visible)
        self.assertEqual(self._text("count_capelin"), "×0")

        inventory.close_button.invoke()
        self.root.update()
        self.assertFalse(inventory.exists)
        self.assertIsNone(inventory.window)

        new_window = self._open_inventory()
        self.assertTrue(inventory.exists)
        self.assertIsNot(new_window, window)
        self.assertTrue(inventory.visible)

    def test_main_move_repositions_inventory_manual_position_kept_until_move(self):
        app = self.app
        window = self._open_inventory()

        window.geometry(f"{INVENTORY_WIDTH}x{INVENTORY_HEIGHT}+40+50")
        self.root.update()
        app.inventory_button.invoke()  # видимое окно не сбрасывает ручную позицию
        hide_window(window)
        self.root.update()
        self.assertTrue(window.geometry().endswith("+40+50"), msg=window.geometry())

        root_x = self.root.winfo_rootx()
        root_y = self.root.winfo_rooty()
        self.root.geometry(f"800x560+{root_x + 120}+{root_y + 80}")
        self.root.update()
        self.root.update_idletasks()

        expected_x, expected_y = inventory_position(
            app._main_rect(), app._inventory.outer_size(),
            work_area_for_window(self.root),
        )
        self.assertEqual(self._text("count_capelin"), "×0")
        geometry = window.geometry()
        self.assertTrue(
            geometry.endswith(f"+{expected_x}+{expected_y}"),
            msg=f"{geometry}, expected +{expected_x}+{expected_y}",
        )

    def test_inventory_outer_frame_is_8px_right_and_top_aligned_to_main(self):
        from penguin_gacha.inventory import window_outer_rect

        app = self.app
        window = self._open_inventory()
        main_outer = window_outer_rect(self.root)
        inv_outer = window_outer_rect(window)
        expected_x, expected_y = inventory_position(
            main_outer, app._inventory.outer_size(),
            work_area_for_window(self.root),
        )
        self.assertEqual(inv_outer[:2], (expected_x, expected_y))
        if expected_x == main_outer[2] + 8:
            self.assertEqual(inv_outer[0], main_outer[2] + 8)
            self.assertEqual(inv_outer[1], main_outer[1])

    def test_minimized_inventory_repositions_when_main_moved_then_restored(self):
        app = self.app
        window = self._open_inventory()
        window.geometry(f"{INVENTORY_WIDTH}x{INVENTORY_HEIGHT}+40+50")
        self.root.update()
        app._inventory.minimize_button.invoke()
        self.root.update()
        self.assertFalse(app._inventory.visible)

        root_x = self.root.winfo_rootx()
        root_y = self.root.winfo_rooty()
        self.root.geometry(f"800x560+{root_x + 120}+{root_y + 80}")
        self.root.update()
        self.root.update_idletasks()

        app.inventory_button.invoke()
        hide_window(window)
        self.root.update()

        expected_x, expected_y = inventory_position(
            app._main_rect(), app._inventory.outer_size(),
            work_area_for_window(self.root),
        )
        self.assertTrue(app._inventory.visible)
        self.assertTrue(
            window.geometry().endswith(f"+{expected_x}+{expected_y}"),
            msg=window.geometry(),
        )

    def test_main_unmap_hides_inventory_and_map_restores(self):
        app = self.app
        window = self._open_inventory()
        self.assertTrue(app._inventory.visible)

        app._on_main_unmap(SimpleNamespace(widget=self.root))
        self.root.update()
        self.assertTrue(app._inventory.exists)
        self.assertFalse(app._inventory.visible)
        self.assertTrue(app._inventory_hidden_with_main)

        app._on_main_map(SimpleNamespace(widget=self.root))
        hide_window(window)
        self.root.update()
        self.assertTrue(app._inventory.visible)
        self.assertIs(app._inventory.window, window)
        self.assertFalse(app._inventory_hidden_with_main)

    def test_separately_minimized_inventory_stays_hidden_after_main_map(self):
        app = self.app
        window = self._open_inventory()
        app._inventory.minimize_button.invoke()
        self.root.update()
        self.assertFalse(app._inventory.visible)

        app._on_main_unmap(SimpleNamespace(widget=self.root))
        app._on_main_map(SimpleNamespace(widget=self.root))
        self.root.update()
        self.assertTrue(app._inventory.exists)
        self.assertFalse(app._inventory.visible)
        self.assertFalse(app._inventory_hidden_with_main)
        self.assertEqual(window.state(), "withdrawn")

    def test_popup_hides_inventory_and_restores_same_position(self):
        app = self.app
        window = self._open_inventory()
        window.geometry(f"{INVENTORY_WIDTH}x{INVENTORY_HEIGHT}+40+50")
        self.root.update()

        states_at_popup: list[bool] = []

        def fake_warning(title, message, parent=None):
            states_at_popup.append(app._inventory.visible)

        with mock.patch.object(
            self.store, "save", side_effect=OSError("disk"),
        ), mock.patch(
            "penguin_gacha.ui.messagebox.showwarning", side_effect=fake_warning,
        ) as warn:
            app.roll_button.invoke()
            hide_window(window)
            self.root.update()

        self.assertEqual(warn.call_count, 1)
        self.assertEqual(len(states_at_popup), 1)
        self.assertFalse(states_at_popup[0], "на время окна инвентарь должен быть скрыт")
        self.assertTrue(app._inventory.exists)
        self.assertTrue(app._inventory.visible)
        self.assertIs(app._inventory.window, window)
        self.assertTrue(window.geometry().endswith("+40+50"), msg=window.geometry())
        self.assertEqual(self._text("count_capelin"), "×1")
        self.assertEqual(self._text("inventory_total"), "Всего круток: 1")

    def test_close_main_closes_inventory_window(self):
        app = self.app
        window = self._open_inventory()
        self.assertTrue(window.winfo_exists())
        app.close()
        with self.assertRaises(tk.TclError):
            window.winfo_exists()
        self.assertFalse(app._inventory.exists)
        with self.assertRaises(tk.TclError):
            self.root.winfo_exists()


class MainStartupTests(unittest.TestCase):
    def test_missing_art_shows_error_and_exits_without_main_window(self):
        fake_root = mock.MagicMock()
        error = ArtAssetError(
            "Не найден файл картинки: fish/tuna.png. "
            "Пересоберите картинки командой: python tools/make_art.py"
        )
        with mock.patch("penguin_gacha.ui.tk.Tk", return_value=fake_root), \
                mock.patch("penguin_gacha.ui.load_assets", side_effect=error), \
                mock.patch("penguin_gacha.ui.messagebox.showerror") as showerror, \
                mock.patch("penguin_gacha.ui.GachaApp") as app_class:
            code = main()

        self.assertEqual(code, 1)
        fake_root.withdraw.assert_called_once_with()
        fake_root.deiconify.assert_not_called()
        fake_root.destroy.assert_called_once_with()
        fake_root.mainloop.assert_not_called()
        app_class.assert_not_called()
        showerror.assert_called_once_with(
            "Ошибка картинок", str(error), parent=fake_root,
        )

    def test_successful_start_creates_app_and_runs_mainloop(self):
        fake_root = mock.MagicMock()
        fake_art = object()
        with mock.patch("penguin_gacha.ui.tk.Tk", return_value=fake_root), \
                mock.patch("penguin_gacha.ui.load_assets", return_value=fake_art), \
                mock.patch("penguin_gacha.ui.messagebox.showerror") as showerror, \
                mock.patch("penguin_gacha.ui.GachaApp") as app_class:
            code = main()

        self.assertEqual(code, 0)
        fake_root.withdraw.assert_called_once_with()
        fake_root.deiconify.assert_called_once_with()
        app_class.assert_called_once_with(fake_root, art=fake_art)
        fake_root.mainloop.assert_called_once_with()
        showerror.assert_not_called()


if __name__ == "__main__":
    unittest.main()
