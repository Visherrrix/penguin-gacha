# -*- coding: utf-8 -*-
import time
import tkinter as tk
import unittest

from penguin_gacha.assets import load_assets
from penguin_gacha.gacha import FISH_POOL
from penguin_gacha.inventory import (
    BLUE,
    CARD_BG,
    CARD_HEIGHT,
    CARD_LINE,
    CARD_WIDTH,
    DRAWER_ANIMATION_MS,
    GRID_COLUMNS,
    GRID_GAP,
    GRID_LEFT,
    GRID_TOP,
    INK,
    LOCKED_BG,
    LOCKED_LINE,
    LOCKED_TEXT,
    MUTED,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
    InventoryDrawer,
)

FISH_IDS = [species.id for species in FISH_POOL]


def zero_counts() -> dict[str, int]:
    return {fish_id: 0 for fish_id in FISH_IDS}


class InventoryDrawerTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self._destroy)
        self.art = load_assets(self.root)
        self.closed_calls = 0
        self.drawer = InventoryDrawer(
            self.root, self.art, animate=False, on_close=self._closed,
        )

    def _closed(self):
        self.closed_calls += 1

    def _destroy(self):
        try:
            self.drawer.close()
        except Exception:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _open(self, counts=None, total=0):
        self.drawer.open(counts if counts is not None else zero_counts(), total)
        self.root.update_idletasks()

    def _text(self, tag):
        canvas = self.drawer.canvas
        items = canvas.find_withtag(tag)
        self.assertTrue(items, msg=f"Нет элемента с тегом {tag}")
        return str(canvas.itemcget(items[0], "text"))

    def test_layout_constants_and_centered_grid_match_spec(self):
        self.assertEqual((WINDOW_WIDTH, WINDOW_HEIGHT), (800, 560))
        self.assertEqual((CARD_WIDTH, CARD_HEIGHT), (113, 152))
        self.assertEqual((GRID_GAP, GRID_COLUMNS), (12, 4))
        self.assertEqual(GRID_LEFT, 156)
        self.assertEqual(GRID_TOP, 92)
        self.assertTrue(150 <= DRAWER_ANIMATION_MS <= 200)

        self._open()
        canvas = self.drawer.canvas
        self.assertEqual(canvas.winfo_manager(), "place")
        place = canvas.place_info()
        self.assertEqual((int(place["x"]), int(place["y"])), (0, 0))
        self.assertEqual((int(place["width"]), int(place["height"])), (800, 560))
        self.assertIs(canvas.master, self.root)

        # Координаты счётчиков: x = 156 + col*125 + 56.5, y = 92 + row*164 + 132.
        self.assertEqual(
            canvas.coords(canvas.find_withtag("count_capelin")[0]), [212.5, 224.0]
        )
        self.assertEqual(
            canvas.coords(canvas.find_withtag("count_mackerel")[0]), [587.5, 224.0]
        )
        self.assertEqual(
            canvas.coords(canvas.find_withtag("count_sprat")[0]), [212.5, 388.0]
        )
        self.assertEqual(
            canvas.coords(canvas.find_withtag("count_goldfish")[0]), [587.5, 388.0]
        )

        points = canvas.coords(canvas.find_withtag("card_capelin")[0])
        xs, ys = points[0::2], points[1::2]
        self.assertEqual((min(xs), max(xs)), (156, 156 + 113))
        self.assertEqual((min(ys), max(ys)), (92, 92 + 152))

    def test_cards_order_content_and_locked_state(self):
        self._open()
        canvas = self.drawer.canvas
        self.assertEqual(self._text("inventory_title"), "Инвентарь")
        self.assertEqual(self._text("inventory_total"), "Всего круток: 0")
        self.assertEqual(self.drawer.close_button.cget("text"), "Закрыть")
        buttons = [w for w in canvas.winfo_children() if isinstance(w, tk.Button)]
        self.assertEqual(len(buttons), 1, "у шторки должна быть ровно одна кнопка")
        self.assertEqual(buttons[0].cget("text"), "Закрыть")
        self.assertNotIn("Свернуть", [b.cget("text") for b in buttons])

        for index, species in enumerate(FISH_POOL):
            row, col = divmod(index, GRID_COLUMNS)
            expected_x = 156 + col * (113 + 12) + 113 / 2
            expected_y = 92 + row * (152 + 12) + 132
            self.assertEqual(self._text(f"name_{species.id}"), species.name)
            self.assertEqual(self._text(f"count_{species.id}"), "×0")
            x, y = canvas.coords(canvas.find_withtag(f"count_{species.id}")[0])
            self.assertAlmostEqual(x, expected_x, places=1)
            self.assertAlmostEqual(y, expected_y, places=1)
            self.assertEqual(canvas.itemcget(f"thumb_{species.id}", "image"),
                             str(self.art.fish_small_gray[species.id]))
            self.assertEqual(canvas.itemcget(f"count_{species.id}", "fill"), LOCKED_TEXT)
            self.assertEqual(canvas.itemcget(f"name_{species.id}", "fill"), LOCKED_TEXT)
            self.assertEqual(canvas.itemcget(f"meta_{species.id}", "fill"), LOCKED_TEXT)
            self.assertEqual(canvas.itemcget(f"card_{species.id}", "fill"), LOCKED_BG)
            self.assertEqual(canvas.itemcget(f"card_{species.id}", "outline"), LOCKED_LINE)

        self.assertEqual(self._text("meta_capelin"), "обычная · 20%")
        self.assertEqual(self._text("meta_mackerel"), "необычная · 15%")
        self.assertEqual(self._text("meta_tuna"), "редкая · 4%")
        self.assertEqual(self._text("meta_goldfish"), "легендарная · 3%")

    def test_update_changes_counts_and_first_catch_card(self):
        self._open()
        counts = zero_counts()
        counts["capelin"] = 2
        counts["goldfish"] = 3
        self.drawer.update(counts, total_rolls=5)
        self.root.update_idletasks()

        self.assertEqual(self._text("inventory_total"), "Всего круток: 5")
        self.assertEqual(self._text("count_capelin"), "×2")
        self.assertEqual(self._text("count_goldfish"), "×3")
        self.assertEqual(self._text("count_tuna"), "×0")

        canvas = self.drawer.canvas
        self.assertEqual(canvas.itemcget("thumb_capelin", "image"),
                         str(self.art.fish_small["capelin"]))
        self.assertEqual(canvas.itemcget("thumb_goldfish", "image"),
                         str(self.art.fish_small["goldfish"]))
        self.assertEqual(canvas.itemcget("thumb_tuna", "image"),
                         str(self.art.fish_small_gray["tuna"]))
        self.assertEqual(canvas.itemcget("count_capelin", "fill"), BLUE)
        self.assertEqual(canvas.itemcget("count_tuna", "fill"), LOCKED_TEXT)
        self.assertEqual(canvas.itemcget("name_capelin", "fill"), INK)
        self.assertEqual(canvas.itemcget("meta_capelin", "fill"), MUTED)
        self.assertEqual(canvas.itemcget("name_goldfish", "fill"), INK)
        self.assertEqual(canvas.itemcget("meta_goldfish", "fill"), MUTED)
        self.assertEqual(canvas.itemcget("name_tuna", "fill"), LOCKED_TEXT)
        self.assertEqual(canvas.itemcget("meta_tuna", "fill"), LOCKED_TEXT)
        self.assertEqual(canvas.itemcget("card_capelin", "fill"), CARD_BG)
        self.assertEqual(canvas.itemcget("card_capelin", "outline"), CARD_LINE)
        self.assertEqual(canvas.itemcget("card_tuna", "fill"), LOCKED_BG)
        self.assertEqual(canvas.itemcget("card_tuna", "outline"), LOCKED_LINE)

    def test_no_toplevel_and_single_drawer_reused(self):
        self.assertFalse(self.drawer.visible)
        self._open()
        self.assertTrue(self.drawer.visible)
        canvas = self.drawer.canvas
        self.assertEqual(
            [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)], [],
        )
        self.assertIs(self.drawer.close_button.master, canvas)

        self.drawer.open(zero_counts(), 0)  # повторное открытие не создаёт второй объект
        self.assertIs(self.drawer.canvas, canvas)
        self.assertEqual(
            len([w for w in self.root.winfo_children() if isinstance(w, tk.Canvas)]),
            1,
        )

    def test_close_button_hides_drawer_and_reopen_updates(self):
        self._open()
        canvas = self.drawer.canvas
        self.assertEqual(canvas.winfo_manager(), "place")
        self.drawer.close_button.invoke()
        self.root.update_idletasks()

        self.assertFalse(self.drawer.visible)
        self.assertEqual(canvas.winfo_manager(), "")
        self.assertEqual(self.closed_calls, 1)
        self.assertFalse(bool(canvas.place_info()))

        counts = zero_counts()
        counts["tuna"] = 4
        self._open(counts, 4)
        self.assertIs(self.drawer.canvas, canvas)
        self.assertTrue(self.drawer.visible)
        self.assertEqual(self._text("count_tuna"), "×4")
        self.assertEqual(self._text("inventory_total"), "Всего круток: 4")
        self.assertEqual(canvas.winfo_manager(), "place")

    def test_update_and_close_before_open_are_safe(self):
        self.drawer.update(zero_counts(), 0)
        self.drawer.close()
        self.assertFalse(self.drawer.visible)
        self.assertEqual(self.closed_calls, 0)
        self._open()
        self.drawer.close()
        self.drawer.close()
        self.assertEqual(self.closed_calls, 1)

    def test_animated_drawer_slides_from_right_to_left_in_time(self):
        drawer = InventoryDrawer(self.root, self.art, animate=True)
        try:
            started = time.monotonic()
            drawer.open(zero_counts(), 0)
            self.assertTrue(drawer.visible)
            self.assertGreater(drawer.offset, 700)
            self.assertLessEqual(drawer.offset, WINDOW_WIDTH)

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
            drawer.close()
        finally:
            drawer.close()


if __name__ == "__main__":
    unittest.main()
