# -*- coding: utf-8 -*-
"""Логика гачи: пул рыб, случайный выбор и коллекция улова."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Protocol, Sequence

TOTAL_WEIGHT = 100


class Rarity(str, Enum):
    COMMON = "common"
    UNCOMMON = "uncommon"
    RARE = "rare"
    LEGENDARY = "legendary"


RARITY_TITLES: dict[Rarity, str] = {
    Rarity.COMMON: "обычная",
    Rarity.UNCOMMON: "необычная",
    Rarity.RARE: "редкая",
    Rarity.LEGENDARY: "легендарная",
}

RARITY_REACTIONS: dict[Rarity, str] = {
    Rarity.COMMON: "Ням!",
    Rarity.UNCOMMON: "Вкусно!",
    Rarity.RARE: "Вот это улов!",
    Rarity.LEGENDARY: "Золотая рыбка! Удача!",
}


class RandomSource(Protocol):
    def random(self) -> float:
        """Вернуть число в диапазоне [0, 1)."""
        ...


@dataclass(frozen=True)
class FishSpecies:
    id: str
    name: str
    rarity: Rarity
    weight: int


FISH_POOL: tuple[FishSpecies, ...] = (
    FishSpecies("capelin", "Мойва", Rarity.COMMON, 20),
    FishSpecies("anchovy", "Хамса", Rarity.COMMON, 20),
    FishSpecies("herring", "Сельдь", Rarity.COMMON, 20),
    FishSpecies("mackerel", "Скумбрия", Rarity.UNCOMMON, 15),
    FishSpecies("sprat", "Килька", Rarity.UNCOMMON, 10),
    FishSpecies("salmon", "Лосось", Rarity.RARE, 8),
    FishSpecies("tuna", "Тунец", Rarity.RARE, 4),
    FishSpecies("goldfish", "Золотая рыбка", Rarity.LEGENDARY, 3),
)


class GachaPool:
    """Набор видов рыб с весами. Сумма весов должна быть равна 100."""

    def __init__(self, species: Sequence[FishSpecies]) -> None:
        items = tuple(species)
        if not items:
            raise ValueError("Пул рыб пуст: нужен хотя бы один вид.")

        seen: set[str] = set()
        for item in items:
            if not item.id:
                raise ValueError("У вида рыбы пустой id.")
            if item.id in seen:
                raise ValueError(f"Вид рыбы с id {item.id!r} повторяется.")
            if item.weight <= 0:
                raise ValueError(
                    f"Вес вида {item.id!r} должен быть больше 0, получено {item.weight}."
                )
            seen.add(item.id)

        total = sum(item.weight for item in items)
        if total != TOTAL_WEIGHT:
            raise ValueError(
                f"Сумма весов должна быть {TOTAL_WEIGHT}, получено {total}."
            )

        self._species = items
        self._bounds: list[tuple[int, FishSpecies]] = []
        running = 0
        for item in items:
            running += item.weight
            self._bounds.append((running, item))

    @property
    def species(self) -> tuple[FishSpecies, ...]:
        return self._species

    def roll(self, rng: RandomSource) -> FishSpecies:
        value = rng.random() * TOTAL_WEIGHT
        for upper, item in self._bounds:
            if value < upper:
                return item
        return self._species[-1]

    def chance_text(self, species: FishSpecies) -> str:
        return f"{species.weight}%"


class Collection:
    """Счётчики выпавших рыб и общего числа круток."""

    def __init__(self, pool: GachaPool) -> None:
        self._species_ids = {item.id for item in pool.species}
        self._counts: dict[str, int] = {item.id: 0 for item in pool.species}
        self._total_rolls = 0

    @property
    def total_rolls(self) -> int:
        return self._total_rolls

    def add(self, species: FishSpecies) -> None:
        if species.id not in self._species_ids:
            raise ValueError(f"Вида {species.id!r} нет в пуле.")
        self._counts[species.id] += 1
        self._total_rolls += 1

    def count(self, species_id: str) -> int:
        return self._counts[species_id]

    def counts(self) -> dict[str, int]:
        return dict(self._counts)


class Gacha:
    """Состояние игры: пул, источник случайности и коллекция."""

    def __init__(self, rng: RandomSource, pool: GachaPool | None = None) -> None:
        self.pool = pool if pool is not None else GachaPool(FISH_POOL)
        self.rng = rng
        self.collection = Collection(self.pool)

    def pull(self) -> FishSpecies:
        species = self.pool.roll(self.rng)
        self.collection.add(species)
        return species
