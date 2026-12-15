# -*- coding: utf-8 -*-
import ctypes
import tkinter as tk
import unittest
from unittest import mock

import penguin_gacha.inventory as inventory_module
from penguin_gacha.assets import load_assets
from penguin_gacha.gacha import FISH_POOL
from tests._gui import hidden_root, hide_window
from penguin_gacha.inventory import (
    BLUE,
    CARD_BG,
    CARD_HEIGHT,
    CARD_LINE,
    CARD_WIDTH,
    GRID_COLUMNS,
    GRID_GAP,
    GRID_MARGIN,
    GRID_TOP,
    INK,
    INVENTORY_HEIGHT,
    INVENTORY_WIDTH,
    LOCKED_BG,
    LOCKED_LINE,
    LOCKED_TEXT,
    MUTED,
    InventoryWindow,
    inventory_position,
    window_outer_rect,
    work_area_for_window,
)

FISH_IDS = [species.id for species in FISH_POOL]


def zero_counts() -> dict[str, int]:
    return {fish_id: 0 for fish_id in FISH_IDS}


class InventoryPositionTests(unittest.TestCase):
    WORK = (0, 0, 1920, 1040)
    INV = (INVENTORY_WIDTH, INVENTORY_HEIGHT)

    def test_places_to_the_right_with_gap_8(self):
        main = (100, 100, 900, 660)
        self.assertEqual(inventory_position(main, self.INV, self.WORK), (908, 100))

    def test_places_to_the_left_when_right_does_not_fit(self):
        main = (900, 100, 1700, 660)
        self.assertEqual(inventory_position(main, self.INV, self.WORK), (372, 100))

    def test_prefers_right_side_when_neither_fits_and_spaces_equal(self):
        work = (0, 0, 1366, 728)
        main = (283, 84, 1083, 644)
        self.assertEqual(inventory_position(main, self.INV, work), (846, 84))

    def test_uses_edge_with_more_free_space_when_neither_side_fits(self):
        work = (0, 0, 1366, 728)
        main = (500, 84, 1300, 644)
        self.assertEqual(inventory_position(main, self.INV, work), (0, 84))

    def test_clamps_vertically_at_bottom_and_top(self):
        main_bottom = (100, 600, 900, 1160)
        self.assertEqual(
            inventory_position(main_bottom, self.INV, self.WORK),
            (908, 1040 - INVENTORY_HEIGHT),
        )
        main_top = (100, -30, 900, 530)
        self.assertEqual(inventory_position(main_top, self.INV, self.WORK), (908, 0))

    def test_minimum_supported_screen_fits_both_windows_side_by_side(self):
        work = (0, 0, 1366, 728)
        main = (0, 80, 800, 640)
        x, y = inventory_position(main, self.INV, work)
        self.assertEqual((x, y), (808, 80))
        self.assertLessEqual(x + INVENTORY_WIDTH, work[2])
        self.assertLessEqual(y + INVENTORY_HEIGHT, work[3])

    def test_work_area_smaller_than_inventory_clamps_to_top_left(self):
        work = (0, 0, 400, 300)
        main = (50, 50, 350, 250)
        self.assertEqual(inventory_position(main, self.INV, work), (0, 0))

    def test_custom_gap(self):
        main = (100, 100, 900, 660)
        self.assertEqual(
            inventory_position(main, self.INV, self.WORK, gap=14),
            (914, 100),
        )

    def test_negative_work_area_origin_is_respected(self):
        work = (-1920, 0, 0, 1040)
        main = (-1800, 100, -1000, 660)
        self.assertEqual(inventory_position(main, self.INV, work), (-992, 100))


class InventoryWindowTests(unittest.TestCase):
    def setUp(self):
        self.root = hidden_root()
        self.addCleanup(self._destroy)
        self.art = load_assets(self.root)
        self.inventory = InventoryWindow(self.root, self.art)
        self.main_rect = (100, 100, 900, 660)
        self.work_area = (0, 0, 1920, 1040)

    def _destroy(self):
        inventory = getattr(self, "inventory", None)
        if inventory is not None:
            inventory.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _open(self, counts=None, total=0, main_rect=None, work_area=None):
        self.inventory.open(
            counts if counts is not None else zero_counts(),
            total,
            main_rect if main_rect is not None else self.main_rect,
            work_area if work_area is not None else self.work_area,
        )
        hide_window(self.inventory.window)
        self.root.update()

    def _text(self, tag):
        canvas = self.inventory.canvas
        items = canvas.find_withtag(tag)
        self.assertTrue(items, msg=f"Нет элемента с тегом {tag}")
        return str(canvas.itemcget(items[0], "text"))

    def test_open_creates_framed_fixed_size_toplevel_at_the_side(self):
        self.assertFalse(self.inventory.exists)
        self.assertFalse(self.inventory.visible)

        self._open()

        window = self.inventory.window
        self.assertIsInstance(window, tk.Toplevel)
        self.assertTrue(self.inventory.exists)
        self.assertTrue(self.inventory.visible)
        self.assertEqual(window.title(), "Инвентарь")
        self.assertEqual(tuple(bool(v) for v in window.resizable()), (False, False))
        self.assertFalse(bool(window.wm_overrideredirect()))
        self.assertTrue(window.transient())
        geometry = window.geometry()
        self.assertTrue(
            geometry.startswith(f"{INVENTORY_WIDTH}x{INVENTORY_HEIGHT}+908+100"),
            msg=geometry,
        )

    def test_cards_order_content_and_pool_order(self):
        self._open()
        canvas = self.inventory.canvas
        self.assertEqual(self._text("inventory_title"), "Инвентарь")
        self.assertEqual(self._text("inventory_total"), "Всего круток: 0")

        for index, species in enumerate(FISH_POOL):
            row, col = divmod(index, GRID_COLUMNS)
            expected_x = GRID_MARGIN + col * (CARD_WIDTH + GRID_GAP) + CARD_WIDTH / 2
            expected_y = GRID_TOP + row * (CARD_HEIGHT + GRID_GAP) + 132
            self.assertEqual(self._text(f"name_{species.id}"), species.name)
            self.assertEqual(self._text(f"count_{species.id}"), "×0")
            x, y = canvas.coords(canvas.find_withtag(f"count_{species.id}")[0])
            self.assertAlmostEqual(x, expected_x, places=1)
            self.assertAlmostEqual(y, expected_y, places=1)
            self.assertEqual(canvas.itemcget(f"thumb_{species.id}", "image"),
                             str(self.art.fish_small_gray[species.id]))
            self.assertEqual(canvas.itemcget(f"count_{species.id}", "fill"), LOCKED_TEXT)

        self.assertEqual(self._text("meta_capelin"), "обычная · 20%")
        self.assertEqual(self._text("meta_mackerel"), "необычная · 15%")
        self.assertEqual(self._text("meta_tuna"), "редкая · 4%")
        self.assertEqual(self._text("meta_goldfish"), "легендарная · 3%")

    def test_layout_constants_and_card_geometry_match_spec(self):
        self.assertEqual((INVENTORY_WIDTH, INVENTORY_HEIGHT), (520, 460))
        self.assertEqual((CARD_WIDTH, CARD_HEIGHT), (113, 152))
        self.assertEqual((GRID_MARGIN, GRID_GAP, GRID_COLUMNS), (16, 12, 4))
        self._open()
        canvas = self.inventory.canvas

        # Литеральные координаты счётчиков: x = 16 + col*125 + 56.5, y = 56 + row*164 + 132.
        self.assertEqual(
            canvas.coords(canvas.find_withtag("count_capelin")[0]), [72.5, 188.0]
        )
        self.assertEqual(
            canvas.coords(canvas.find_withtag("count_mackerel")[0]), [447.5, 188.0]
        )
        self.assertEqual(
            canvas.coords(canvas.find_withtag("count_sprat")[0]), [72.5, 352.0]
        )
        self.assertEqual(
            canvas.coords(canvas.find_withtag("count_goldfish")[0]), [447.5, 352.0]
        )

        points = canvas.coords(canvas.find_withtag("card_capelin")[0])
        xs = points[0::2]
        ys = points[1::2]
        self.assertEqual(min(xs), 16)
        self.assertEqual(max(xs), 16 + 113)
        self.assertEqual(min(ys), 56)
        self.assertEqual(max(ys), 56 + 152)

    def test_update_changes_counts_and_first_catch_card(self):
        self._open()
        counts = zero_counts()
        counts["capelin"] = 2
        counts["goldfish"] = 3
        self.inventory.update(counts, total_rolls=5)
        self.root.update_idletasks()

        self.assertEqual(self._text("inventory_total"), "Всего круток: 5")
        self.assertEqual(self._text("count_capelin"), "×2")
        self.assertEqual(self._text("count_goldfish"), "×3")
        self.assertEqual(self._text("count_tuna"), "×0")
        self.assertEqual(self._text("count_salmon"), "×0")

        canvas = self.inventory.canvas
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

    def test_minimize_hides_window_and_inventory_button_restores_same_window(self):
        self._open()
        window = self.inventory.window
        self.inventory.minimize_button.invoke()
        self.assertTrue(self.inventory.exists)
        self.assertFalse(self.inventory.visible)
        self.assertEqual(window.state(), "withdrawn")

        counts = zero_counts()
        counts["tuna"] = 1
        self.inventory.open(counts, 1, self.main_rect, self.work_area)
        hide_window(self.inventory.window)
        self.root.update()
        self.assertIs(self.inventory.window, window)
        self.assertTrue(self.inventory.visible)
        self.assertEqual(self._text("count_tuna"), "×1")
        self.assertEqual(self._text("inventory_total"), "Всего круток: 1")

    def test_close_button_and_window_manager_close_destroy_window(self):
        self._open()
        first = self.inventory.window
        first_id = first.winfo_id()
        self.inventory.close_button.invoke()
        self.assertFalse(self.inventory.exists)
        self.assertIsNone(self.inventory.window)

        self._open()
        second = self.inventory.window
        self.assertNotEqual(second.winfo_id(), first_id)
        handler = second.protocol("WM_DELETE_WINDOW")
        self.assertTrue(handler)
        second.tk.call(handler)
        self.assertFalse(self.inventory.exists)

        self._open()
        self.assertTrue(self.inventory.exists)

    def test_repeated_open_does_not_duplicate_or_reset_manual_position(self):
        self._open()
        window = self.inventory.window
        window.geometry(f"{INVENTORY_WIDTH}x{INVENTORY_HEIGHT}+40+50")
        self.root.update()
        before = window.geometry()

        counts = zero_counts()
        counts["herring"] = 4
        self.inventory.open(counts, 4, self.main_rect, self.work_area)
        hide_window(self.inventory.window)
        self.root.update()

        self.assertIs(self.inventory.window, window)
        self.assertTrue(window.geometry().endswith("+40+50"), msg=window.geometry())
        self.assertNotEqual(before, "")
        self.assertEqual(self._text("count_herring"), "×4")
        self.assertEqual(self._text("inventory_total"), "Всего круток: 4")

    def test_reposition_follows_main_window_and_clamps_vertically(self):
        self._open()
        window = self.inventory.window
        window.geometry(f"{INVENTORY_WIDTH}x{INVENTORY_HEIGHT}+40+50")
        self.root.update()

        new_main = (300, 130, 1100, 690)
        self.inventory.reposition(new_main, self.work_area)
        self.root.update()
        self.assertTrue(window.geometry().startswith(
            f"{INVENTORY_WIDTH}x{INVENTORY_HEIGHT}+1108+130"), msg=window.geometry())

        low_main = (300, 650, 1100, 1210)
        self.inventory.reposition(low_main, self.work_area)
        self.root.update()
        low_x, low_y = inventory_position(
            low_main, self.inventory.outer_size(), self.work_area,
        )
        self.assertTrue(window.geometry().startswith(
            f"{INVENTORY_WIDTH}x{INVENTORY_HEIGHT}+{low_x}+{low_y}"),
            msg=window.geometry())

    def test_open_after_minimize_keeps_manual_position(self):
        self._open()
        window = self.inventory.window
        window.geometry(f"{INVENTORY_WIDTH}x{INVENTORY_HEIGHT}+40+50")
        self.root.update()

        self.inventory.minimize_button.invoke()
        self.root.update()
        self.inventory.open(zero_counts(), 0, (500, 200, 1300, 760), self.work_area)
        hide_window(window)
        self.root.update()

        self.assertIs(self.inventory.window, window)
        self.assertTrue(self.inventory.visible)
        self.assertTrue(window.geometry().endswith("+40+50"), msg=window.geometry())

    def test_reposition_places_outer_windows_with_gap_and_aligned_top(self):
        self._open(main_rect=(100, 100, 900, 660), work_area=(0, 0, 1920, 1040))
        window = self.inventory.window
        main_outer = (100, 100, 900, 660)
        inv_outer = window_outer_rect(window)
        expected_x, expected_y = inventory_position(
            main_outer, self.inventory.outer_size(), (0, 0, 1920, 1040),
        )
        self.assertEqual(inv_outer[:2], (expected_x, expected_y))
        self.assertEqual(inv_outer[0], main_outer[2] + 8)
        self.assertEqual(inv_outer[1], main_outer[1])
        self.assertLessEqual(inv_outer[2], 1920)
        self.assertLessEqual(inv_outer[3], 1040)

    def test_show_restores_hidden_window_preserving_manual_position(self):
        self._open()
        window = self.inventory.window
        window.geometry(f"{INVENTORY_WIDTH}x{INVENTORY_HEIGHT}+40+50")
        self.root.update()

        self.inventory.hide()
        self.root.update()
        self.assertTrue(self.inventory.exists)
        self.assertFalse(self.inventory.visible)

        counts = zero_counts()
        counts["salmon"] = 2
        self.inventory.show(counts, total_rolls=2)
        hide_window(self.inventory.window)
        self.root.update()

        self.assertIs(self.inventory.window, window)
        self.assertTrue(self.inventory.visible)
        self.assertTrue(window.geometry().endswith("+40+50"), msg=window.geometry())
        self.assertEqual(self._text("count_salmon"), "×2")
        self.assertEqual(self._text("inventory_total"), "Всего круток: 2")

    def test_operations_on_closed_window_are_safe(self):
        self._open()
        self.inventory.close()
        counts = zero_counts()
        counts["tuna"] = 1
        self.inventory.update(counts, 1)
        self.inventory.hide()
        self.inventory.show(counts, 1)
        self.inventory.reposition(self.main_rect, self.work_area)
        self.inventory.close()
        self.assertFalse(self.inventory.exists)
        self.assertFalse(self.inventory.visible)

    def test_work_area_uses_rc_work_not_full_monitor(self):
        class FakeUser32:
            def __init__(self):
                def monitor_from_window(hwnd, flags):
                    return 123

                def get_monitor_info_w(monitor, ptr):
                    info = ptr._obj
                    info.rcMonitor.left, info.rcMonitor.top = 0, 0
                    info.rcMonitor.right, info.rcMonitor.bottom = 2048, 1152
                    info.rcWork.left, info.rcWork.top = 10, 20
                    info.rcWork.right, info.rcWork.bottom = 2038, 1092
                    return 1

                self.MonitorFromWindow = monitor_from_window
                self.GetMonitorInfoW = get_monitor_info_w

        class FakeWindow:
            def wm_frame(self):
                return "0x1"

        with mock.patch.object(
            inventory_module, "_get_user32", return_value=FakeUser32(),
        ):
            self.assertEqual(
                work_area_for_window(FakeWindow()), (10, 20, 2038, 1092),
            )

    def test_work_area_falls_back_to_screen_size_on_error(self):
        class FakeWindow:
            def wm_frame(self):
                raise OSError("no winapi")

            def winfo_screenwidth(self):
                return 1366

            def winfo_screenheight(self):
                return 768

        with mock.patch.object(
            inventory_module, "_get_user32", side_effect=OSError("no winapi"),
        ):
            self.assertEqual(
                work_area_for_window(FakeWindow()), (0, 0, 1366, 768),
            )

    def test_work_area_has_positive_size(self):
        left, top, right, bottom = work_area_for_window(self.root)
        self.assertGreater(right, left)
        self.assertGreater(bottom, top)
        self.assertGreaterEqual(right - left, 640)
        self.assertGreaterEqual(bottom - top, 480)


if __name__ == "__main__":
    unittest.main()
