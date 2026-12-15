# -*- coding: utf-8 -*-
import re
import shutil
import struct
import tempfile
import tkinter as tk
import unittest
from pathlib import Path

from penguin_gacha.assets import (
    ASSETS_DIR,
    FISH_DIR,
    FISH_LARGE_SIZE,
    FISH_SMALL_SIZE,
    PENGUIN_SIZE,
    REBUILD_COMMAND,
    ArtAssetError,
    load_assets,
)
from penguin_gacha.gacha import FISH_POOL

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FISH_IDS = [species.id for species in FISH_POOL]


def png_ihdr(path: Path) -> tuple[int, int, int, int]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not PNG")
    length, chunk_type = struct.unpack(">I4s", data[8:16])
    if length != 13 or chunk_type != b"IHDR":
        raise ValueError("no IHDR")
    width, height, bit_depth, color_type = struct.unpack(">IIBB", data[16:26])
    return width, height, bit_depth, color_type


class PngContractTests(unittest.TestCase):
    def expected_files(self) -> list[tuple[Path, tuple[int, int]]]:
        files = [(ASSETS_DIR / "penguin.png", PENGUIN_SIZE)]
        for fish_id in FISH_IDS:
            files.extend([
                (FISH_DIR / f"{fish_id}.png", FISH_LARGE_SIZE),
                (FISH_DIR / f"{fish_id}_small.png", FISH_SMALL_SIZE),
                (FISH_DIR / f"{fish_id}_small_gray.png", FISH_SMALL_SIZE),
            ])
        return files

    def test_25_png_files_exist_and_match_ihdr_contract(self):
        expected = self.expected_files()
        self.assertEqual(len(expected), 25)
        for path, size in expected:
            with self.subTest(file=path.name):
                self.assertTrue(path.is_file(), msg=str(path))
                width, height, bit_depth, color_type = png_ihdr(path)
                self.assertEqual((width, height), size)
                self.assertEqual(bit_depth, 8)
                self.assertEqual(color_type, 6, "ожидается RGBA")

        expected_names = {path.name for path, _ in expected if path.parent == FISH_DIR}
        actual_names = {path.name for path in FISH_DIR.glob("*.png")}
        self.assertEqual(actual_names, expected_names)

    def test_reference_images_stay_in_assets_and_are_not_expected(self):
        self.assertTrue((ASSETS_DIR / "blue-pingvi.png").is_file())
        self.assertTrue((ASSETS_DIR / "dark-pingvi.png").is_file())
        expected_names = {path.name for path, _ in self.expected_files()}
        self.assertNotIn("blue-pingvi.png", expected_names)
        self.assertNotIn("dark-pingvi.png", expected_names)

    def test_penguin_is_exact_byte_copy_of_dark_reference(self):
        self.assertEqual(
            (ASSETS_DIR / "penguin.png").read_bytes(),
            (ASSETS_DIR / "dark-pingvi.png").read_bytes(),
        )
        self.assertEqual((ASSETS_DIR / "penguin.png").stat().st_size, 40169)

    def test_no_pillow_imports_in_app_or_tests(self):
        pattern = re.compile(r"^\s*(?:import\s+PIL\b|from\s+PIL\b)")
        for folder in (PROJECT_ROOT / "penguin_gacha", PROJECT_ROOT / "tests"):
            for path in folder.rglob("*.py"):
                text = path.read_text(encoding="utf-8")
                for line in text.splitlines():
                    self.assertIsNone(
                        pattern.match(line),
                        msg=f"Pillow запрещён в {path.relative_to(PROJECT_ROOT)}",
                    )

    def test_generator_exists_in_project_tools(self):
        generator = PROJECT_ROOT / "tools" / "make_art.py"
        self.assertTrue(generator.is_file())


class AssetLoadTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self._destroy)

    def _destroy(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def test_load_assets_returns_all_photoimages_with_transparent_corners(self):
        art = load_assets(self.root)

        self.assertIsInstance(art.penguin, tk.PhotoImage)
        self.assertEqual((art.penguin.width(), art.penguin.height()), PENGUIN_SIZE)
        self.assertEqual(set(art.fish_large), set(FISH_IDS))
        self.assertEqual(set(art.fish_small), set(FISH_IDS))
        self.assertEqual(set(art.fish_small_gray), set(FISH_IDS))

        photos = [("penguin", art.penguin, PENGUIN_SIZE)]
        for fish_id in FISH_IDS:
            photos.append((fish_id, art.fish_large[fish_id], FISH_LARGE_SIZE))
            photos.append((f"{fish_id}_small", art.fish_small[fish_id], FISH_SMALL_SIZE))
            photos.append((f"{fish_id}_gray", art.fish_small_gray[fish_id], FISH_SMALL_SIZE))

        self.assertEqual(len(photos), 25)
        for name, photo, size in photos:
            with self.subTest(image=name):
                self.assertIsInstance(photo, tk.PhotoImage)
                self.assertEqual((photo.width(), photo.height()), size)
                w, h = size
                for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
                    self.assertTrue(
                        photo.transparency_get(x, y),
                        msg=f"{name}: угол ({x}, {y}) не прозрачный",
                    )

    def test_helper_returns_expected_variants(self):
        art = load_assets(self.root)
        self.assertIs(art.large("goldfish"), art.fish_large["goldfish"])
        self.assertIs(art.small("tuna", True), art.fish_small["tuna"])
        self.assertIs(art.small("tuna", False), art.fish_small_gray["tuna"])

    def _copy_assets(self, tmpdir: str) -> Path:
        target = Path(tmpdir) / "assets"
        shutil.copytree(ASSETS_DIR, target)
        return target

    def test_missing_file_gives_clear_error_with_filename_and_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = self._copy_assets(tmp)
            (base / "fish" / "tuna.png").unlink()
            with self.assertRaises(ArtAssetError) as ctx:
                load_assets(self.root, base)
            message = str(ctx.exception)
            self.assertIn("fish/tuna.png", message)
            self.assertIn(REBUILD_COMMAND, message)

    def test_missing_penguin_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = self._copy_assets(tmp)
            (base / "penguin.png").unlink()
            with self.assertRaises(ArtAssetError) as ctx:
                load_assets(self.root, base)
            self.assertIn("penguin.png", str(ctx.exception))
            self.assertIn(REBUILD_COMMAND, str(ctx.exception))

    def test_corrupt_file_gives_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = self._copy_assets(tmp)
            (base / "fish" / "mackerel_small.png").write_bytes(b"not a png")
            with self.assertRaises(ArtAssetError) as ctx:
                load_assets(self.root, base)
            message = str(ctx.exception)
            self.assertIn("fish/mackerel_small.png", message)
            self.assertIn(REBUILD_COMMAND, message)

    def test_wrong_size_file_gives_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = self._copy_assets(tmp)
            shutil.copyfile(
                base / "fish" / "salmon.png",
                base / "fish" / "salmon_small.png",
            )
            with self.assertRaises(ArtAssetError) as ctx:
                load_assets(self.root, base)
            message = str(ctx.exception)
            self.assertIn("fish/salmon_small.png", message)
            self.assertIn("Неверный размер", message)
            self.assertIn(REBUILD_COMMAND, message)


if __name__ == "__main__":
    unittest.main()
