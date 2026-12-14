# -*- coding: utf-8 -*-
import time
import tkinter as tk
import unittest

from penguin_gacha.gacha import Gacha
from penguin_gacha.ui import GachaApp, FISH_END_Y


class FixedRng:
    def __init__(self, *values: float) -> None:
        self._values = iter(values)

    def random(self) -> float:
        return next(self._values)


class UiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self._destroy)

    def _destroy(self) -> None:
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _make_app(self, *values: float, animate: bool = False, **kwargs) -> GachaApp:
        gacha = Gacha(FixedRng(*values))
        app = GachaApp(self.root, gacha=gacha, animate=animate, **kwargs)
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


if __name__ == "__main__":
    unittest.main()
