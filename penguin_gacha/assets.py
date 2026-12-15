# -*- coding: utf-8 -*-
"""Загрузка картинок приложения через стандартный tk.PhotoImage."""
from __future__ import annotations

import os
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path

from .gacha import FISH_POOL

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
FISH_DIR = ASSETS_DIR / "fish"
REBUILD_COMMAND = "python tools/make_art.py"

PENGUIN_SIZE = (238, 250)
FISH_LARGE_SIZE = (160, 100)
FISH_SMALL_SIZE = (96, 64)


class ArtAssetError(Exception):
    """Картинка отсутствует, не читается или имеет неверный размер."""


@dataclass(frozen=True)
class ArtAssets:
    penguin: tk.PhotoImage
    fish_large: dict[str, tk.PhotoImage]
    fish_small: dict[str, tk.PhotoImage]
    fish_small_gray: dict[str, tk.PhotoImage]

    def large(self, species_id: str) -> tk.PhotoImage:
        return self.fish_large[species_id]

    def small(self, species_id: str, caught: bool) -> tk.PhotoImage:
        source = self.fish_small if caught else self.fish_small_gray
        return source[species_id]


def _expected_files(base_dir: Path) -> list[tuple[Path, tuple[int, int]]]:
    items: list[tuple[Path, tuple[int, int]]] = [
        (base_dir / "penguin.png", PENGUIN_SIZE),
    ]
    for species in FISH_POOL:
        items.extend([
            (base_dir / "fish" / f"{species.id}.png", FISH_LARGE_SIZE),
            (base_dir / "fish" / f"{species.id}_small.png", FISH_SMALL_SIZE),
            (base_dir / "fish" / f"{species.id}_small_gray.png", FISH_SMALL_SIZE),
        ])
    return items


def _label(path: Path, base_dir: Path) -> str:
    try:
        return path.relative_to(base_dir).as_posix()
    except ValueError:
        return path.name


def _load_photo(master: tk.Misc | None, path: Path, label: str,
                expected_size: tuple[int, int]) -> tk.PhotoImage:
    if not path.is_file():
        raise ArtAssetError(
            f"Не найден файл картинки: {label}. "
            f"Пересоберите картинки командой: {REBUILD_COMMAND}"
        )
    try:
        photo = tk.PhotoImage(master=master, file=str(path))
    except (tk.TclError, OSError):
        raise ArtAssetError(
            f"Не удалось прочитать файл картинки: {label}. "
            f"Пересоберите картинки командой: {REBUILD_COMMAND}"
        ) from None
    size = (photo.width(), photo.height())
    if size != expected_size:
        raise ArtAssetError(
            f"Неверный размер файла картинки: {label} ({size[0]}×{size[1]}, "
            f"нужно {expected_size[0]}×{expected_size[1]}). "
            f"Пересоберите картинки командой: {REBUILD_COMMAND}"
        )
    return photo


def load_assets(master: tk.Misc | None = None,
                base_dir: str | os.PathLike[str] | None = None) -> ArtAssets:
    """Проверить и загрузить все 25 PNG. При ошибке — ArtAssetError."""
    root = Path(base_dir) if base_dir is not None else ASSETS_DIR
    expected = _expected_files(root)

    for path, _ in expected:
        if not path.is_file():
            label = _label(path, root)
            raise ArtAssetError(
                f"Не найден файл картинки: {label}. "
                f"Пересоберите картинки командой: {REBUILD_COMMAND}"
            )

    loaded: dict[Path, tk.PhotoImage] = {}
    for path, size in expected:
        loaded[path] = _load_photo(master, path, _label(path, root), size)

    penguin = loaded[root / "penguin.png"]
    fish_large: dict[str, tk.PhotoImage] = {}
    fish_small: dict[str, tk.PhotoImage] = {}
    fish_small_gray: dict[str, tk.PhotoImage] = {}
    for species in FISH_POOL:
        fish_large[species.id] = loaded[root / "fish" / f"{species.id}.png"]
        fish_small[species.id] = loaded[root / "fish" / f"{species.id}_small.png"]
        fish_small_gray[species.id] = loaded[
            root / "fish" / f"{species.id}_small_gray.png"
        ]
    return ArtAssets(
        penguin=penguin,
        fish_large=fish_large,
        fish_small=fish_small,
        fish_small_gray=fish_small_gray,
    )
