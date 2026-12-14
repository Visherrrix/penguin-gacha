# -*- coding: utf-8 -*-
"""Логика гачи: пул рыб, случайный выбор и коллекция улова."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Mapping, Protocol, Sequence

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


@dataclass(frozen=True)
class GameState:
    """Сериализуемое состояние прогресса: счётчики, крутки и последняя рыба."""

    total_rolls: int
    counts: dict[str, int]
    last_fish: str | None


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

    def by_id(self, species_id: str | None) -> FishSpecies | None:
        for item in self._species:
            if item.id == species_id:
                return item
        return None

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

    def validate_counts(self, counts: Mapping[str, int], total_rolls: int) -> dict[str, int]:
        if type(total_rolls) is not int or total_rolls < 0:
            raise ValueError("Число круток должно быть целым неотрицательным числом.")
        if not isinstance(counts, Mapping):
            raise ValueError("Счётчики должны быть отображением вид -> количество.")
        if set(counts.keys()) != self._species_ids:
            raise ValueError("Счётчики должны содержать ровно все виды пула.")
        restored: dict[str, int] = {}
        for species_id in self._counts:
            value = counts[species_id]
            if type(value) is not int or value < 0:
                raise ValueError(
                    f"Счётчик вида {species_id!r} должен быть целым неотрицательным числом."
                )
            restored[species_id] = value
        if sum(restored.values()) != total_rolls:
            raise ValueError("Сумма счётчиков не равна числу круток.")
        return restored

    def restore(self, counts: Mapping[str, int], total_rolls: int) -> None:
        restored = self.validate_counts(counts, total_rolls)
        self._counts = restored
        self._total_rolls = total_rolls


class Gacha:
    """Состояние игры: пул, источник случайности и коллекция."""

    def __init__(self, rng: RandomSource, pool: GachaPool | None = None) -> None:
        self.pool = pool if pool is not None else GachaPool(FISH_POOL)
        self.rng = rng
        self.collection = Collection(self.pool)
        self.last_species: FishSpecies | None = None

    def pull(self) -> FishSpecies:
        species = self.pool.roll(self.rng)
        self.collection.add(species)
        self.last_species = species
        return species

    def snapshot(self) -> GameState:
        return GameState(
            total_rolls=self.collection.total_rolls,
            counts=self.collection.counts(),
            last_fish=self.last_species.id if self.last_species is not None else None,
        )

    def restore(self, state: GameState) -> None:
        if not isinstance(state, GameState):
            raise ValueError("Ожидалось состояние игры GameState.")
        restored_counts = self.collection.validate_counts(state.counts, state.total_rolls)
        last_species: FishSpecies | None = None
        if state.last_fish is not None:
            last_species = self.pool.by_id(state.last_fish)
            if last_species is None:
                raise ValueError(f"Неизвестный вид последней рыбы: {state.last_fish!r}.")
        if state.total_rolls == 0:
            if last_species is not None:
                raise ValueError("При нуле круток последняя рыба должна отсутствовать.")
        else:
            if last_species is None:
                raise ValueError("При ненулевом числе круток последняя рыба должна быть указана.")
            if restored_counts[last_species.id] <= 0:
                raise ValueError("Счётчик последней рыбы должен быть больше 0.")
        self.collection.restore(restored_counts, state.total_rolls)
        self.last_species = last_species
