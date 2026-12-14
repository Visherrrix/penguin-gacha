# -*- coding: utf-8 -*-
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

from penguin_gacha.gacha import FISH_POOL, Gacha, GameState
from penguin_gacha.storage import (
    CORRUPT_WARNING,
    SAVE_ERROR_MESSAGE,
    SaveStore,
)
from penguin_gacha.ui import AUTOSAVE_INTERVAL_MS, FISH_END_Y, GachaApp


class FixedRng:
    def __init__(self, *values: float) -> None:
        self._values = iter(values)

    def random(self) -> float:
        return next(self._values)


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
            animate=animate, **kwargs,
        )
        self.root.update_idletasks()
        return app

    def _text(self, canvas: tk.Canvas, tag: str) -> str:
        items = canvas.find_withtag(tag)
        self.assertTrue(items, f"Нет элемента с тегом {tag}")
        return str(canvas.itemcget(items[0], "text"))

    def test_initial_state(self):
        app = self._make_app(0.0)
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 0")
        self.assertEqual(self._text(app.canvas, "result_name"), "Пока пусто")
        self.assertIn("Крутить", self._text(app.canvas, "result_meta"))
        for species in app.gacha.pool.species:
            self.assertEqual(self._text(app.canvas, f"count_{species.id}"), "0")
        self.assertEqual(app.canvas.find_withtag("speech"), ())
        self.assertEqual(app.canvas.find_withtag("dropped_fish"), ())
        self.assertEqual(str(app.roll_button.cget("state")), "normal")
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
        self.assertEqual(self._text(app.canvas, "count_goldfish"), "1")
        self.assertEqual(self._text(app.canvas, "count_capelin"), "0")
        self.assertTrue(app.canvas.find_withtag("dropped_fish"))
        self.assertEqual(str(app.roll_button.cget("state")), "normal")

        app.roll_button.invoke()
        self.root.update_idletasks()
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 2")
        self.assertEqual(self._text(app.canvas, "result_name"), "Хамса")
        self.assertEqual(self._text(app.canvas, "result_meta"), "обычная · 20%")
        self.assertEqual(self._text(app.canvas, "reaction"), "Ням!")
        self.assertEqual(self._text(app.canvas, "count_anchovy"), "1")
        self.assertEqual(self._text(app.canvas, "count_goldfish"), "1")

        app.roll_button.invoke()
        self.root.update_idletasks()
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 3")
        self.assertEqual(self._text(app.canvas, "result_name"), "Мойва")
        self.assertEqual(self._text(app.canvas, "count_capelin"), "1")
        self.assertEqual(sum(app.gacha.collection.counts().values()), 3)

    def test_repeated_species_counter_accumulates(self):
        app = self._make_app(0.0, 0.0, 0.0)
        for expected in (1, 2, 3):
            app.roll_button.invoke()
            self.assertEqual(self._text(app.canvas, "count_capelin"), str(expected))
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 3")
        self.assertEqual(self._text(app.canvas, "result_name"), "Мойва")

    def test_default_animation_moves_fish_and_delays_reaction(self):
        app = self._make_app(0.0, animate=True)
        started = time.monotonic()
        app.roll_button.invoke()

        self.assertEqual(str(app.roll_button.cget("state")), "disabled")
        self.assertEqual(app.canvas.find_withtag("reaction"), ())
        start_bbox = app.canvas.bbox("dropped_fish")
        self.assertIsNotNone(start_bbox)
        self.assertLess(start_bbox[1], 100)

        app.roll()  # прямой повторный вызов во время анимации игнорируется

        saw_waiting_frame = False
        deadline = started + 3.0
        while time.monotonic() < deadline and str(app.roll_button.cget("state")) != "normal":
            self.root.update()
            if str(app.roll_button.cget("state")) == "disabled":
                self.assertEqual(app.canvas.find_withtag("reaction"), ())
                saw_waiting_frame = True
            time.sleep(0.005)
        elapsed = time.monotonic() - started
        self.root.update_idletasks()

        self.assertTrue(saw_waiting_frame)
        self.assertEqual(str(app.roll_button.cget("state")), "normal")
        self.assertGreaterEqual(elapsed, 0.45)
        self.assertLess(elapsed, 1.6)
        self.assertEqual(self._text(app.canvas, "reaction"), "Ням!")
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 1")

        end_bbox = app.canvas.bbox("dropped_fish")
        self.assertIsNotNone(end_bbox)
        self.assertGreater(end_bbox[3], FISH_END_Y)
        self.assertLess(end_bbox[3], FISH_END_Y + 40)
        self.assertGreater(end_bbox[1], start_bbox[1] + 200)

    def test_new_roll_replaces_previous_fish(self):
        app = self._make_app(0.0, 0.0)
        app.roll()
        first_count = len(app.canvas.find_withtag("dropped_fish"))
        self.assertGreater(first_count, 0)
        app.roll()
        self.assertEqual(len(app.canvas.find_withtag("dropped_fish")), first_count)
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 2")

    def test_instant_roll_places_fish_at_end(self):
        app = self._make_app(0.0, animate=False)
        app.roll()
        bbox = app.canvas.bbox("dropped_fish")
        self.assertIsNotNone(bbox)
        self.assertGreater(bbox[3], FISH_END_Y)
        self.assertLess(bbox[3], FISH_END_Y + 40)

    def test_animation_disables_button_then_enables(self):
        app = self._make_app(0.97, animate=True, animation_ms=60, frame_ms=10)

        app.roll_button.invoke()
        self.assertEqual(str(app.roll_button.cget("state")), "disabled")
        app.roll_button.invoke()  # клик во время анимации игнорируется

        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and str(app.roll_button.cget("state")) != "normal":
            self.root.update()
            time.sleep(0.005)
        self.root.update()

        self.assertEqual(str(app.roll_button.cget("state")), "normal")
        self.assertEqual(self._text(app.canvas, "result_name"), "Золотая рыбка")
        self.assertEqual(self._text(app.canvas, "total_rolls"), "Всего круток: 1")
        self.assertEqual(self._text(app.canvas, "reaction"), "Золотая рыбка! Удача!")
        self.assertEqual(self._text(app.canvas, "count_goldfish"), "1")

        fish_items = app.canvas.find_withtag("dropped_fish")
        self.assertTrue(fish_items)
        bbox = app.canvas.bbox("dropped_fish")
        self.assertIsNotNone(bbox)
        self.assertGreater(bbox[3], FISH_END_Y - 10)

    def test_click_after_animation_adds_second_fish(self):
        app = self._make_app(0.0, 0.97, animate=True, animation_ms=40, frame_ms=10)

        for expected_rolls in (1, 2):
            app.roll_button.invoke()
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline and str(app.roll_button.cget("state")) != "normal":
                self.root.update()
                time.sleep(0.005)
            self.root.update()
            self.assertEqual(
                self._text(app.canvas, "total_rolls"),
                f"Всего круток: {expected_rolls}",
            )

        self.assertEqual(self._text(app.canvas, "count_capelin"), "1")
        self.assertEqual(self._text(app.canvas, "count_goldfish"), "1")
        self.assertEqual(self._text(app.canvas, "reaction"), "Золотая рыбка! Удача!")

    def test_restores_saved_progress_and_last_fish_without_animation(self):
        counts = {species.id: 0 for species in FISH_POOL}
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
        self.assertEqual(self._text(app.canvas, "count_capelin"), "4")
        self.assertEqual(self._text(app.canvas, "count_goldfish"), "1")
        self.assertEqual(self._text(app.canvas, "count_tuna"), "0")
        self.assertEqual(str(app.roll_button.cget("state")), "normal")

        bbox = app.canvas.bbox("dropped_fish")
        self.assertIsNotNone(bbox)
        self.assertGreater(bbox[3], FISH_END_Y)
        self.assertLess(bbox[3], FISH_END_Y + 40)
        self.assertEqual(self.save_path.read_text(encoding="utf-8"), saved_text)

    def test_restores_empty_save_as_fresh_state(self):
        counts = {species.id: 0 for species in FISH_POOL}
        self.store.save(GameState(total_rolls=0, counts=counts, last_fish=None))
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
        self.assertEqual(self._text(app.canvas, "count_goldfish"), "2")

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


if __name__ == "__main__":
    unittest.main()
