# -*- coding: utf-8 -*-
"""Генератор картинок приложения: 24 PNG рыб; пингвин копируется из dark-pingvi.png.

Запуск из папки penguin-gacha/:

    python tools/make_art.py

Pillow нужен только этому генератору. Само приложение читает готовые PNG
через стандартный tk.PhotoImage и от Pillow не зависит.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from penguin_gacha.gacha import FISH_POOL  # noqa: E402

ASSETS_DIR = ROOT / "penguin_gacha" / "assets"
FISH_DIR = ASSETS_DIR / "fish"

SCALE = 8
OUTLINE = "#2B3038"

PENGUIN_SIZE = (238, 250)
FISH_LARGE_SIZE = (160, 100)
FISH_SMALL_SIZE = (96, 64)
# 160x100 -> 90x56: остаются прозрачные поля по краям миниатюры 96x64.
SMALL_FISH_SIZE = (90, 56)


class Pen:
    """Рисует в координатах базового холста через увеличенный холст."""

    def __init__(self, image: Image.Image, scale: int = SCALE) -> None:
        self.image = image
        self.scale = scale
        self.draw = ImageDraw.Draw(image)

    def _c(self, value: float) -> int:
        return int(round(value * self.scale))

    def _box(self, box):
        return [self._c(v) for v in box]

    def _points(self, points):
        return [(self._c(x), self._c(y)) for x, y in points]

    def ellipse(self, box, fill=None, outline=None, width: float = 0) -> None:
        outline = outline or None
        self.draw.ellipse(
            self._box(box), fill=fill, outline=outline,
            width=max(1, self._c(width)) if width and outline else 0,
        )

    def polygon(self, points, fill=None, outline=None, width: float = 0) -> None:
        outline = outline or None
        self.draw.polygon(
            self._points(points), fill=fill, outline=outline,
            width=max(1, self._c(width)) if width and outline else 1,
        )

    def line(self, points, fill, width: float) -> None:
        self.draw.line(
            self._points(points), fill=fill, width=max(1, self._c(width)),
            joint="curve",
        )

    def rounded_rect(self, box, radius: float, fill=None, outline=None,
                     width: float = 0) -> None:
        outline = outline or None
        self.draw.rounded_rectangle(
            self._box(box), radius=self._c(radius), fill=fill, outline=outline,
            width=max(1, self._c(width)) if width and outline else 0,
        )


def _new_canvas(width: int, height: int) -> Image.Image:
    return Image.new("RGBA", (width * SCALE, height * SCALE), (0, 0, 0, 0))


def _remove_tiny_components(image: Image.Image, min_area: int = 3) -> None:
    """Удалить одиночные пиксели и мелкие оторванные островки альфы."""
    width, height = image.size
    pixels = image.load()
    visited: set[tuple[int, int]] = set()
    for y in range(height):
        for x in range(width):
            if (x, y) in visited or pixels[x, y][3] == 0:
                continue
            stack = [(x, y)]
            visited.add((x, y))
            component: list[tuple[int, int]] = []
            while stack:
                cx, cy = stack.pop()
                component.append((cx, cy))
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        if dx == 0 and dy == 0:
                            continue
                        nx, ny = cx + dx, cy + dy
                        if not (0 <= nx < width and 0 <= ny < height):
                            continue
                        if (nx, ny) in visited or pixels[nx, ny][3] == 0:
                            continue
                        visited.add((nx, ny))
                        stack.append((nx, ny))
            if len(component) < min_area:
                for cx, cy in component:
                    pixels[cx, cy] = (0, 0, 0, 0)


def _resize_clean(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Уменьшить RGBA через премультиплицированную альфу и очистить края."""
    premultiplied = image.convert("RGBa")
    result = premultiplied.resize(size, Image.Resampling.LANCZOS).convert("RGBA")
    pixels = result.load()
    width, height = result.size
    for y in range(height):
        for x in range(width):
            r, g, b, a = pixels[x, y]
            if a < 16:
                pixels[x, y] = (0, 0, 0, 0)
    _remove_tiny_components(result)
    return result


def _finish(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    return _resize_clean(image, size)


# ---------------------------------------------------------------------------
# Рыбы
# ---------------------------------------------------------------------------

FISH_COLORS = {
    "capelin": {
        "body": "#B7D2E3", "belly": "#ECF6FB", "back": "#8FB4CC",
        "fin": "#9DBFD5", "tail": "#8FB4CC",
    },
    "anchovy": {
        "body": "#A6CADF", "belly": "#F2FAFF", "back": "#6E9FBC",
        "fin": "#8DB5CD", "tail": "#7FAAC4",
    },
    "herring": {
        "body": "#8FB8C8", "belly": "#E5F2F5", "back": "#5E8FA4",
        "fin": "#6E9DB0", "tail": "#5E8FA4",
    },
    "mackerel": {
        "body": "#58ABA2", "belly": "#DDF2EE", "back": "#2F7A79",
        "fin": "#3F8C86", "tail": "#3F8C86",
    },
    "sprat": {
        "body": "#5BB4CB", "belly": "#E2F5FA", "back": "#378AA5",
        "fin": "#4A9DB5", "tail": "#4A9DB5",
    },
    "salmon": {
        "body": "#F28F86", "belly": "#FBE3DD", "back": "#D9675F",
        "fin": "#E27B73", "tail": "#E27B73",
    },
    "tuna": {
        "body": "#3F6DAE", "belly": "#D6E3F4", "back": "#2C4F85",
        "fin": "#FFC83D", "tail": "#2C4F85",
    },
    "goldfish": {
        "body": "#FFC83D", "belly": "#FFE79A", "back": "#FFA928",
        "fin": "#FFA928", "tail": "#FFA928",
    },
}


def _draw_eye(p: Pen, x: float, y: float, outline: str = OUTLINE) -> None:
    p.ellipse((x - 6.5, y - 6.5, x + 6.5, y + 6.5), fill="#FFFFFF", outline=outline, width=1.6)
    p.ellipse((x - 3.3, y - 3.3, x + 3.3, y + 3.3), fill="#232830", outline="")
    p.ellipse((x - 2.2, y - 3.2, x - 0.5, y - 1.5), fill="#FFFFFF", outline="")


def _draw_mouth(p: Pen, x: float, y: float, outline: str = OUTLINE) -> None:
    p.line([(x, y), (x - 6, y + 2.5), (x - 11, y + 1)], fill=outline, width=1.6)


def _draw_sparkle(p: Pen, cx: float, cy: float, radius: float,
                  fill: str = "#FFE066", outline: str = "#C98A00") -> None:
    k = 0.28 * radius
    points = [
        (cx, cy - radius), (cx + k, cy - k), (cx + radius, cy), (cx + k, cy + k),
        (cx, cy + radius), (cx - k, cy + k), (cx - radius, cy), (cx - k, cy - k),
    ]
    p.polygon(points, fill=fill, outline=outline, width=0.9)


def _base_fish(p: Pen, colors: dict[str, str], *, tail_size: float = 1.0,
               body_box=(30, 33, 136, 67), eye_x: float = 116,
               eye_y: float = 45, mouth_x: float = 134, mouth_y: float = 51) -> None:
    # Хвост.
    tx, ty = 38, 50
    s = tail_size
    p.polygon(
        [(tx, ty), (tx - 30 * s, ty - 24 * s), (tx - 21 * s, ty),
         (tx - 30 * s, ty + 24 * s)],
        fill=colors["tail"], outline=OUTLINE, width=2.4,
    )
    # Спинной плавник.
    bx0, by0, bx1, by1 = body_box
    p.polygon(
        [(bx0 + 26, by0 + 3), (bx0 + 40, by0 - 14), (bx0 + 60, by0 + 4)],
        fill=colors["fin"], outline=OUTLINE, width=2.0,
    )
    # Тело.
    p.ellipse(body_box, fill=colors["body"], outline=OUTLINE, width=2.8)
    # Брюшко.
    p.ellipse(
        (bx0 + 12, by1 - 15, bx1 - 12, by1 - 2),
        fill=colors["belly"], outline="",
    )
    _draw_eye(p, eye_x, eye_y)
    _draw_mouth(p, mouth_x, mouth_y)


def _fish_capelin(p: Pen) -> None:
    c = FISH_COLORS["capelin"]
    _base_fish(p, c, tail_size=0.9, body_box=(34, 36, 134, 64),
               eye_x=115, eye_y=46, mouth_x=132, mouth_y=52)
    # Боковая светлая полоска.
    p.ellipse((50, 48, 106, 54), fill="#F7FCFF", outline="")
    p.polygon([(74, 58), (88, 73), (98, 59)], fill=c["fin"], outline=OUTLINE, width=1.8)


def _fish_anchovy(p: Pen) -> None:
    c = FISH_COLORS["anchovy"]
    _base_fish(p, c, tail_size=1.0, body_box=(32, 35, 135, 65),
               eye_x=115, eye_y=45, mouth_x=133, mouth_y=52)
    # Яркая серебристая полоса вдоль тела.
    p.ellipse((44, 47, 124, 54), fill="#F6FDFF", outline="")
    p.ellipse((50, 39, 114, 46), fill=c["back"], outline="")
    _draw_eye(p, 115, 45)
    p.polygon([(72, 59), (86, 75), (98, 60)], fill=c["fin"], outline=OUTLINE, width=1.8)


def _fish_herring(p: Pen) -> None:
    c = FISH_COLORS["herring"]
    _base_fish(p, c, tail_size=1.05, body_box=(28, 32, 138, 68),
               eye_x=117, eye_y=45, mouth_x=135, mouth_y=52)
    p.ellipse((46, 37, 120, 49), fill=c["back"], outline="")
    p.ellipse((46, 56, 122, 66), fill=c["belly"], outline="")
    for x, y in ((60, 42), (74, 40), (90, 41), (104, 43)):
        p.ellipse((x - 2, y - 2, x + 2, y + 2), fill="#3F6B7C", outline="")
    _draw_eye(p, 117, 45)
    p.polygon([(74, 60), (88, 76), (99, 61)], fill=c["fin"], outline=OUTLINE, width=1.8)


def _fish_mackerel(p: Pen) -> None:
    c = FISH_COLORS["mackerel"]
    _base_fish(p, c, tail_size=1.0, body_box=(28, 32, 136, 68),
               eye_x=116, eye_y=45, mouth_x=134, mouth_y=52)
    p.ellipse((46, 37, 120, 50), fill=c["back"], outline="")
    # Тёмные полосы на спине.
    for x in (58, 70, 82, 94, 106):
        p.polygon(
            [(x, 40), (x + 6, 40), (x - 1, 54), (x - 7, 54)],
            fill="#1F5A5C", outline="",
        )
    p.ellipse((44, 55, 122, 66), fill=c["belly"], outline="")
    _draw_eye(p, 116, 45)
    p.polygon([(72, 60), (86, 76), (98, 61)], fill=c["fin"], outline=OUTLINE, width=1.8)


def _fish_sprat(p: Pen) -> None:
    c = FISH_COLORS["sprat"]
    _base_fish(p, c, tail_size=0.85, body_box=(36, 38, 132, 62),
               eye_x=115, eye_y=46, mouth_x=131, mouth_y=52)
    p.ellipse((50, 41, 118, 51), fill=c["back"], outline="")
    p.ellipse((48, 54, 120, 62), fill=c["belly"], outline="")
    # Тёмные точки у жабр.
    for y in (45, 50, 55):
        p.ellipse((96, y - 1.5, 99, y + 1.5), fill="#1F4F61", outline="")
    _draw_eye(p, 115, 46)
    p.polygon([(76, 58), (88, 73), (97, 59)], fill=c["fin"], outline=OUTLINE, width=1.8)


def _fish_salmon(p: Pen) -> None:
    c = FISH_COLORS["salmon"]
    _base_fish(p, c, tail_size=1.05, body_box=(26, 32, 136, 68),
               eye_x=116, eye_y=45, mouth_x=134, mouth_y=52)
    p.ellipse((46, 37, 120, 49), fill=c["back"], outline="")
    p.ellipse((42, 56, 122, 66), fill=c["belly"], outline="")
    for x, y in ((56, 40), (70, 38), (86, 41), (102, 39), (116, 43)):
        p.ellipse((x - 2, y - 2, x + 2, y + 2), fill="#8E3F3A", outline="")
    _draw_eye(p, 116, 45)
    p.polygon([(72, 60), (86, 77), (99, 61)], fill=c["fin"], outline=OUTLINE, width=1.8)


def _fish_tuna(p: Pen) -> None:
    c = FISH_COLORS["tuna"]
    # Жёлтые дополнительные плавнички позади тела.
    for x in (32, 42, 52):
        p.polygon([(x, 35), (x + 7, 24), (x + 12, 36)], fill=c["fin"], outline=OUTLINE, width=1.4)
        p.polygon([(x, 65), (x + 7, 76), (x + 12, 64)], fill=c["fin"], outline=OUTLINE, width=1.4)
    _base_fish(p, c, tail_size=1.12, body_box=(26, 31, 134, 69),
               eye_x=115, eye_y=45, mouth_x=132, mouth_y=53)
    p.ellipse((46, 37, 118, 49), fill=c["back"], outline="")
    p.ellipse((40, 56, 122, 67), fill=c["belly"], outline="")
    _draw_eye(p, 115, 45)
    p.polygon([(76, 60), (92, 78), (104, 60)], fill=c["fin"], outline=OUTLINE, width=2.0)


def _fish_goldfish(p: Pen) -> None:
    c = FISH_COLORS["goldfish"]
    # Пышный волнистый хвост.
    p.polygon(
        [(40, 50), (10, 18), (24, 43), (6, 50), (25, 55), (10, 82), (42, 59)],
        fill=c["tail"], outline=OUTLINE, width=2.4,
    )
    # Верхний и боковой плавники.
    p.polygon([(62, 34), (78, 13), (94, 34)], fill=c["fin"], outline=OUTLINE, width=2.2)
    p.polygon([(78, 60), (93, 80), (104, 60)], fill=c["fin"], outline=OUTLINE, width=2.0)
    # Тело.
    p.ellipse((34, 32, 128, 68), fill=c["body"], outline=OUTLINE, width=2.8)
    p.ellipse((46, 53, 118, 65), fill=c["belly"], outline="")
    p.ellipse((54, 37, 106, 46), fill=c["back"], outline="")
    _draw_eye(p, 108, 45, outline="#6E4700")
    _draw_mouth(p, 126, 52, outline="#6E4700")
    # Блеск: отдельные искры в свободном поле вокруг тела и хвоста.
    _draw_sparkle(p, 20, 11, 5.5)
    _draw_sparkle(p, 140, 20, 5.5)
    _draw_sparkle(p, 142, 77, 4.5)
    _draw_sparkle(p, 27, 84, 4.5)


FISH_DRAWERS = {
    "capelin": _fish_capelin,
    "anchovy": _fish_anchovy,
    "herring": _fish_herring,
    "mackerel": _fish_mackerel,
    "sprat": _fish_sprat,
    "salmon": _fish_salmon,
    "tuna": _fish_tuna,
    "goldfish": _fish_goldfish,
}


def render_fish(species_id: str) -> Image.Image:
    image = _new_canvas(*FISH_LARGE_SIZE)
    pen = Pen(image)
    FISH_DRAWERS[species_id](pen)
    return _finish(image, FISH_LARGE_SIZE)


def make_small(large: Image.Image) -> Image.Image:
    resized = _resize_clean(large, SMALL_FISH_SIZE)
    canvas = Image.new("RGBA", FISH_SMALL_SIZE, (0, 0, 0, 0))
    x = (FISH_SMALL_SIZE[0] - SMALL_FISH_SIZE[0]) // 2
    y = (FISH_SMALL_SIZE[1] - SMALL_FISH_SIZE[1]) // 2
    canvas.alpha_composite(resized, (x, y))
    return canvas


def make_gray(small: Image.Image) -> Image.Image:
    red, green, blue, alpha = small.split()
    gray = Image.merge("RGB", (red, green, blue)).convert("L")
    gray = gray.point(lambda value: int(value * 0.55 + 100))
    alpha = alpha.point(lambda value: int(value * 0.78))
    result = Image.merge("RGBA", (gray, gray, gray, alpha))
    pixels = result.load()
    for y in range(result.height):
        for x in range(result.width):
            if pixels[x, y][3] == 0:
                pixels[x, y] = (0, 0, 0, 0)
    return result


# ---------------------------------------------------------------------------
# Пингвин
# ---------------------------------------------------------------------------

# Пингвин не перерисовывается: build_all копирует dark-pingvi.png в penguin.png.


# ---------------------------------------------------------------------------
# Сборка
# ---------------------------------------------------------------------------

def build_all(assets_dir: Path = ASSETS_DIR) -> list[Path]:
    fish_dir = assets_dir / "fish"
    fish_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []

    penguin_src = assets_dir / "dark-pingvi.png"
    if not penguin_src.is_file():
        raise FileNotFoundError(f"Нет референса пингвина: {penguin_src}")
    penguin_path = assets_dir / "penguin.png"
    penguin_path.write_bytes(penguin_src.read_bytes())
    saved.append(penguin_path)

    for species in FISH_POOL:
        large = render_fish(species.id)
        small = make_small(large)
        gray = make_gray(small)
        targets = (
            (fish_dir / f"{species.id}.png", large),
            (fish_dir / f"{species.id}_small.png", small),
            (fish_dir / f"{species.id}_small_gray.png", gray),
        )
        for path, image in targets:
            image.save(path, format="PNG")
            saved.append(path)
    return saved


def main() -> None:
    saved = build_all()
    print(f"Готово: 24 PNG рыб и penguin.png (копия dark-pingvi.png) в {ASSETS_DIR}")


if __name__ == "__main__":
    main()
