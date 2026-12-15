# -*- coding: utf-8 -*-
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

from penguin_gacha.assets import ArtAssetError, load_assets
from penguin_gacha.gacha import FISH_POOL, Gacha, GameState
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


class FixedRng:
    def __init__(self, *values: float) -> None:
        self._values = iter(values)

    def random(self) -> float:
        return next(self._values)


def zero_counts() -> dict[str, int]:
    return {species.id: 0 for species in FISH_POOL}


def _sleep_at_least(seconds: float) -> None:
    """Пауза не короче seconds по монотонным часам (sleep на Windows может проснуться раньше)."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        time.sleep(min(0.01, max(0.0, deadline - time.monotonic())))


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

    def test_initial_state_main_layout_and_penguin_position(self):
        app = self._make_app(0.0)
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 0")
        self.assertEqual(self._text(app.canvas, "result_name"), "Пока пусто")
        self.assertEqual(
            self._text(app.canvas, "result_meta"), "Нажми «Поймать рыбу»",
        )
        self.assertEqual(app.roll_button.cget("text"), "Поймать рыбу")
        self.assertEqual(app.inventory_button.cget("text"), "Инвентарь")
        self.assertEqual(app.art.penguin.width(), 238)
        self.assertEqual(app.art.penguin.height(), 250)

        bbox = app.canvas.bbox("penguin")
        self.assertIsNotNone(bbox)
        left, top, right, bottom = bbox
        self.assertAlmostEqual((left + right) / 2, 280, delta=1)
        self.assertAlmostEqual(top, 192, delta=2)
        self.assertAlmostEqual(bottom, 442, delta=2)
        self.assertGreaterEqual(bottom, 414)
        self.assertLessEqual(bottom, 452)
        self.assertLess(bottom, 487)  # не перекрывает кнопку «Поймать рыбу»

        self.assertEqual(app.canvas.find_withtag("speech"), ())
        self.assertEqual(app.canvas.find_withtag("dropped_fish"), ())
        self.assertEqual(app.canvas.find_withtag("count_capelin"), ())
        self.assertEqual(app.canvas.find_withtag("count_goldfish"), ())
        self.assertEqual(str(app.roll_button.cget("state")), "normal")
        self.assertEqual(str(app.inventory_button.cget("state")), "normal")
        self.assertFalse(app._drawer.visible)
        self.assertEqual(
            [w for w in app.root.winfo_children() if isinstance(w, tk.Toplevel)], [],
        )
        self.assertFalse(self.save_path.exists())
        self.assertFalse(self.save_path.parent.exists())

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
        self.assertAlmostEqual((start_bbox[1] + start_bbox[3]) / 2, 92, delta=2)
        self.assertEqual(self._fish_image_name(app.canvas), str(self.art.fish_large["capelin"]))

        app.roll()  # прямой повторный вызов во время анимации игнорируется
        app.open_inventory()  # шторка во время анимации не открывается
        self.assertFalse(app._drawer.visible)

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
        self.assertAlmostEqual((end_bbox[0] + end_bbox[2]) / 2, 280, delta=1)
        self.assertAlmostEqual((end_bbox[1] + end_bbox[3]) / 2, 381, delta=2)
        self.assertGreater(end_bbox[1], start_bbox[1] + 200)

    def test_new_roll_replaces_previous_fish(self):
        app = self._make_app(0.0, 0.0)
        app.roll()
        self.assertEqual(len(app.canvas.find_withtag("dropped_fish")), 1)
        app.roll()
        self.assertEqual(len(app.canvas.find_withtag("dropped_fish")), 1)
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 2")

    def test_instant_roll_places_fish_at_spec_point(self):
        app = self._make_app(0.0, animate=False)
        app.roll()
        self.assertEqual(FISH_END_Y, 381)
        bbox = app.canvas.bbox("dropped_fish")
        self.assertIsNotNone(bbox)
        self.assertAlmostEqual((bbox[0] + bbox[2]) / 2, 280, delta=1)
        self.assertAlmostEqual((bbox[1] + bbox[3]) / 2, 381, delta=2)
        self.assertLess(bbox[3], 487)
        self.assertEqual(self._fish_image_name(app.canvas), str(self.art.fish_large["capelin"]))

    def test_animation_disables_buttons_then_enables(self):
        app = self._make_app(0.97, animate=True, animation_ms=60, frame_ms=10)

        app.roll_button.invoke()
        self.assertEqual(str(app.roll_button.cget("state")), "disabled")
        self.assertEqual(str(app.inventory_button.cget("state")), "disabled")
        app.roll_button.invoke()

        self._wait_until_normal(app)

        self.assertEqual(str(app.roll_button.cget("state")), "normal")
        self.assertEqual(str(app.inventory_button.cget("state")), "normal")
        self.assertEqual(self._text(app.canvas, "result_name"), "Золотая рыбка")
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 1")
        self.assertEqual(self._text(app.canvas, "reaction"), "Золотая рыбка! Удача!")
        self.assertEqual(self._fish_image_name(app.canvas), str(self.art.fish_large["goldfish"]))
        bbox = app.canvas.bbox("dropped_fish")
        self.assertIsNotNone(bbox)
        self.assertAlmostEqual((bbox[1] + bbox[3]) / 2, 381, delta=2)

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

    def test_inventory_opens_as_inline_drawer_blocks_main_and_closes(self):
        app = self._make_app(0.0, animate=False)
        app.inventory_button.invoke()
        self.root.update_idletasks()

        drawer = app._drawer
        self.assertTrue(drawer.visible)
        self.assertIsInstance(drawer.canvas, tk.Canvas)
        self.assertIs(drawer.canvas.master, app.root)
        self.assertEqual(drawer.canvas.winfo_manager(), "place")
        place = drawer.canvas.place_info()
        self.assertEqual((int(place["x"]), int(place["y"])), (0, 0))
        self.assertEqual((int(place["width"]), int(place["height"])), (800, 560))
        self.assertEqual(
            [w for w in app.root.winfo_children() if isinstance(w, tk.Toplevel)], [],
        )
        self.assertEqual(drawer.close_button.cget("text"), "Закрыть")
        self.assertFalse(hasattr(drawer, "minimize_button"))
        drawer_buttons = [
            w for w in drawer.canvas.winfo_children() if isinstance(w, tk.Button)
        ]
        self.assertEqual(len(drawer_buttons), 1)
        self.assertEqual(drawer_buttons[0].cget("text"), "Закрыть")
        self.assertNotIn("Свернуть", [b.cget("text") for b in drawer_buttons])
        self.assertEqual(
            sorted(w.cget("text") for w in (app.roll_button, app.inventory_button, drawer.close_button)),
            sorted(["Поймать рыбу", "Инвентарь", "Закрыть"]),
        )
        self.assertEqual(str(app.roll_button.cget("state")), "disabled")
        self.assertEqual(str(app.inventory_button.cget("state")), "disabled")
        self.assertEqual(self._text(drawer.canvas, "inventory_title"), "Инвентарь")
        self.assertEqual(self._text(drawer.canvas, "inventory_total"), "Всего круток: 0")
        self.assertEqual(self._text(drawer.canvas, "count_capelin"), "×0")

        # Пока шторка открыта, крутка недоступна.
        app.roll_button.invoke()
        app.roll()
        self.assertEqual(app.gacha.collection.total_rolls, 0)
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 0")
        app.open_inventory()
        self.assertIs(app._drawer.canvas, drawer.canvas)
        self.assertEqual(
            len([w for w in app.root.winfo_children() if isinstance(w, tk.Canvas)]), 2,
        )

        drawer.close_button.invoke()
        self.root.update_idletasks()
        self.assertFalse(drawer.visible)
        self.assertEqual(str(app.roll_button.cget("state")), "normal")
        self.assertEqual(str(app.inventory_button.cget("state")), "normal")
        self.assertEqual(drawer.canvas.winfo_manager(), "")

    def test_drawer_reopen_shows_latest_counts_and_first_catch(self):
        app = self._make_app(0.0, 0.0, 0.0, animate=False)
        app.inventory_button.invoke()
        app._drawer.close_button.invoke()
        self.root.update_idletasks()
        self.assertFalse(app._drawer.visible)

        for _ in range(3):
            app.roll_button.invoke()
        app.inventory_button.invoke()
        self.root.update_idletasks()

        drawer = app._drawer
        canvas = drawer.canvas
        self.assertTrue(drawer.visible)
        self.assertEqual(self._text(canvas, "inventory_total"), "Всего круток: 3")
        self.assertEqual(self._text(canvas, "count_capelin"), "×3")
        self.assertEqual(self._text(canvas, "count_tuna"), "×0")
        self.assertEqual(canvas.itemcget("thumb_capelin", "image"),
                         str(self.art.fish_small["capelin"]))
        self.assertEqual(canvas.itemcget("thumb_tuna", "image"),
                         str(self.art.fish_small_gray["tuna"]))

        drawer.close_button.invoke()
        self.root.update_idletasks()
        self.assertFalse(drawer.visible)
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 3")

    def test_drawer_slides_from_right_to_left_and_blocks_during_animation(self):
        app = self._make_app(0.0, animate=True, animation_ms=40, frame_ms=10)
        app.roll_button.invoke()
        app.open_inventory()  # во время анимации крутки шторка не открывается
        self.assertFalse(app._drawer.visible)
        self._wait_until_normal(app)

        started = time.monotonic()
        app.open_inventory()
        drawer = app._drawer
        self.assertTrue(drawer.visible)
        self.assertGreater(drawer.offset, 700)

        deadline = started + 2.0
        while time.monotonic() < deadline and drawer.offset > 0:
            self.root.update()
            time.sleep(0.005)
        elapsed = time.monotonic() - started
        self.root.update_idletasks()

        self.assertEqual(drawer.offset, 0.0)
        self.assertEqual(int(drawer.canvas.place_info()["x"]), 0)
        self.assertGreaterEqual(elapsed, 0.12)
        self.assertLess(elapsed, 0.8)
        self.assertEqual(self._text(drawer.canvas, "inventory_total"), "Всего круток: 1")
        drawer.close_button.invoke()
        self.root.update_idletasks()
        self.assertFalse(drawer.visible)
        self.assertEqual(str(app.roll_button.cget("state")), "normal")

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
        self.assertAlmostEqual((bbox[0] + bbox[2]) / 2, 280, delta=1)
        self.assertAlmostEqual((bbox[1] + bbox[3]) / 2, 381, delta=2)
        self.assertEqual(self.save_path.read_text(encoding="utf-8"), saved_text)

        app.inventory_button.invoke()
        self.root.update_idletasks()
        drawer = app._drawer
        self.assertEqual(self._text(drawer.canvas, "inventory_total"), "Всего круток: 5")
        self.assertEqual(self._text(drawer.canvas, "count_capelin"), "×4")
        self.assertEqual(self._text(drawer.canvas, "count_goldfish"), "×1")
        self.assertEqual(self._text(drawer.canvas, "count_tuna"), "×0")
        drawer.close_button.invoke()
        self.root.update_idletasks()
        self.assertFalse(drawer.visible)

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

    def test_close_with_drawer_open_saves_and_closes(self):
        app = self._make_app(0.0, autosave_interval_ms=10000)
        app.roll_button.invoke()
        self.assertEqual(self.store.load().state.total_rolls, 1)
        app.inventory_button.invoke()
        self.root.update_idletasks()
        self.assertTrue(app._drawer.visible)
        app.close()
        saved = self.store.load().state
        self.assertEqual(saved.total_rolls, 1)
        self.assertEqual(saved.last_fish, "capelin")
        self.assertFalse(app._drawer.visible)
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

        app.roll_button.invoke()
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
            app = self._make_app(0.0, 0.0, 0.0, autosave_interval_ms=50)

            app.roll_button.invoke()
            self.assertEqual(warn.call_count, 1)
            self.assertTrue(app._autosaver.dirty)

            failing["on"] = False
            _sleep_at_least(0.06)
            app.roll_button.invoke()
            self.assertFalse(app._autosaver.dirty)
            self.assertEqual(save_mock.call_count, 2)
            self.assertEqual(warn.call_count, 1)

            failing["on"] = True
            _sleep_at_least(0.06)
            app.roll_button.invoke()
            self.assertEqual(save_mock.call_count, 3)
            self.assertEqual(warn.call_count, 2)
            self.assertTrue(app._autosaver.dirty)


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
