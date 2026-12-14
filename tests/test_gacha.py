# -*- coding: utf-8 -*-
import random
import subprocess
import sys
import unittest
from pathlib import Path

from penguin_gacha.gacha import (
    FISH_POOL,
    RARITY_REACTIONS,
    RARITY_TITLES,
    TOTAL_WEIGHT,
    FishSpecies,
    Gacha,
    GachaPool,
    GameState,
    Rarity,
)


class FixedRng:
    def __init__(self, *values: float) -> None:
        self._values = iter(values)

    def random(self) -> float:
        return next(self._values)


class PoolTests(unittest.TestCase):
    def test_default_pool_matches_spec(self):
        expected = [
            ("capelin", "Мойва", Rarity.COMMON, 20),
            ("anchovy", "Хамса", Rarity.COMMON, 20),
            ("herring", "Сельдь", Rarity.COMMON, 20),
            ("mackerel", "Скумбрия", Rarity.UNCOMMON, 15),
            ("sprat", "Килька", Rarity.UNCOMMON, 10),
            ("salmon", "Лосось", Rarity.RARE, 8),
            ("tuna", "Тунец", Rarity.RARE, 4),
            ("goldfish", "Золотая рыбка", Rarity.LEGENDARY, 3),
        ]
        actual = [(s.id, s.name, s.rarity, s.weight) for s in FISH_POOL]
        self.assertEqual(actual, expected)

    def test_weights_are_positive_and_sum_to_100(self):
        self.assertTrue(all(s.weight > 0 for s in FISH_POOL))
        self.assertEqual(sum(s.weight for s in FISH_POOL), TOTAL_WEIGHT)

    def test_rarity_shares(self):
        by_rarity = {rarity: 0 for rarity in Rarity}
        for species in FISH_POOL:
            by_rarity[species.rarity] += species.weight
        self.assertEqual(by_rarity, {
            Rarity.COMMON: 60,
            Rarity.UNCOMMON: 25,
            Rarity.RARE: 12,
            Rarity.LEGENDARY: 3,
        })

    def test_chance_text(self):
        pool = GachaPool(FISH_POOL)
        for species in pool.species:
            self.assertEqual(pool.chance_text(species), f"{species.weight}%")

    def test_pool_rejects_empty(self):
        with self.assertRaisesRegex(ValueError, "Пул"):
            GachaPool([])

    def test_pool_rejects_non_positive_weight(self):
        for bad_weight, other_weight in ((0, 100), (-5, 105)):
            with self.subTest(weight=bad_weight):
                items = [
                    FishSpecies("bad", "Плохая", Rarity.COMMON, bad_weight),
                    FishSpecies("ok", "Норм", Rarity.COMMON, other_weight),
                ]
                with self.assertRaisesRegex(ValueError, "Вес"):
                    GachaPool(items)

    def test_pool_rejects_wrong_sum(self):
        for second_weight in (40, 60):
            with self.subTest(second_weight=second_weight):
                items = [
                    FishSpecies("a", "Первая", Rarity.COMMON, 50),
                    FishSpecies("b", "Вторая", Rarity.COMMON, second_weight),
                ]
                with self.assertRaisesRegex(ValueError, "Сумма весов"):
                    GachaPool(items)

    def test_pool_rejects_duplicate_ids(self):
        items = [
            FishSpecies("a", "Первая", Rarity.COMMON, 50),
            FishSpecies("a", "Вторая", Rarity.COMMON, 50),
        ]
        with self.assertRaisesRegex(ValueError, "повторяется"):
            GachaPool(items)


class RollTests(unittest.TestCase):
    def test_boundaries_return_expected_species(self):
        cases = [
            (0.0, "capelin"),
            (0.199999, "capelin"),
            (0.20, "anchovy"),
            (0.399999, "anchovy"),
            (0.40, "herring"),
            (0.599999, "herring"),
            (0.60, "mackerel"),
            (0.749999, "mackerel"),
            (0.75, "sprat"),
            (0.849999, "sprat"),
            (0.85, "salmon"),
            (0.929999, "salmon"),
            (0.93, "tuna"),
            (0.969999, "tuna"),
            (0.97, "goldfish"),
            (0.999999, "goldfish"),
        ]
        pool = GachaPool(FISH_POOL)
        for value, expected_id in cases:
            with self.subTest(value=value):
                species = pool.roll(FixedRng(value))
                self.assertEqual(species.id, expected_id)

    def test_same_seed_gives_same_sequence(self):
        first = Gacha(random.Random(123))
        second = Gacha(random.Random(123))
        first_ids = [first.pull().id for _ in range(50)]
        second_ids = [second.pull().id for _ in range(50)]
        self.assertEqual(first_ids, second_ids)

    def test_seeded_distribution_of_rarities(self):
        rolls = 100_000
        gacha = Gacha(random.Random(42))
        rarity_counts = {rarity: 0 for rarity in Rarity}
        for _ in range(rolls):
            rarity_counts[gacha.pull().rarity] += 1

        expected = {
            Rarity.COMMON: 0.60,
            Rarity.UNCOMMON: 0.25,
            Rarity.RARE: 0.12,
            Rarity.LEGENDARY: 0.03,
        }
        for rarity, share in expected.items():
            actual = rarity_counts[rarity] / rolls
            self.assertAlmostEqual(
                actual, share, delta=0.01,
                msg=f"{rarity.value}: {actual:.4f} вместо {share:.4f}",
            )

    def test_reactions_and_titles_match_spec(self):
        self.assertEqual(RARITY_REACTIONS, {
            Rarity.COMMON: "Ням!",
            Rarity.UNCOMMON: "Вкусно!",
            Rarity.RARE: "Вот это улов!",
            Rarity.LEGENDARY: "Золотая рыбка! Удача!",
        })
        self.assertEqual(RARITY_TITLES, {
            Rarity.COMMON: "обычная",
            Rarity.UNCOMMON: "необычная",
            Rarity.RARE: "редкая",
            Rarity.LEGENDARY: "легендарная",
        })


class GameStateTests(unittest.TestCase):
    def test_pull_sets_last_species_and_snapshot(self):
        gacha = Gacha(FixedRng(0.0, 0.97))
        gacha.pull()
        gacha.pull()
        state = gacha.snapshot()
        self.assertEqual(state.total_rolls, 2)
        self.assertEqual(state.last_fish, "goldfish")
        self.assertEqual(state.counts["capelin"], 1)
        self.assertEqual(state.counts["goldfish"], 1)
        self.assertEqual(state.counts["tuna"], 0)
        self.assertEqual(len(state.counts), 8)
        self.assertEqual(gacha.last_species.id, "goldfish")

    def test_fresh_snapshot(self):
        gacha = Gacha(FixedRng(0.0))
        state = gacha.snapshot()
        self.assertEqual(state.total_rolls, 0)
        self.assertIsNone(state.last_fish)
        self.assertEqual(set(state.counts), {s.id for s in FISH_POOL})
        self.assertTrue(all(value == 0 for value in state.counts.values()))

    def test_restore_valid_state(self):
        gacha = Gacha(FixedRng(0.0))
        counts = {s.id: 0 for s in FISH_POOL}
        counts["capelin"] = 4
        counts["goldfish"] = 1
        state = GameState(total_rolls=5, counts=counts, last_fish="goldfish")
        gacha.restore(state)
        self.assertEqual(gacha.snapshot(), state)
        self.assertEqual(gacha.collection.total_rolls, 5)
        self.assertEqual(gacha.collection.count("capelin"), 4)
        self.assertEqual(gacha.collection.count("goldfish"), 1)
        self.assertEqual(gacha.last_species.id, "goldfish")

    def test_restore_can_reset_to_fresh_state(self):
        gacha = Gacha(FixedRng(0.0))
        gacha.pull()
        fresh = GameState(
            total_rolls=0,
            counts={s.id: 0 for s in FISH_POOL},
            last_fish=None,
        )
        gacha.restore(fresh)
        self.assertEqual(gacha.snapshot(), fresh)
        self.assertIsNone(gacha.last_species)

    def test_restore_rejects_invalid_states_without_mutation(self):
        gacha = Gacha(FixedRng(0.0))
        gacha.pull()
        before = gacha.snapshot()
        base = {s.id: 0 for s in FISH_POOL}

        cases = [
            ("unknown last_fish", GameState(1, {**base, "capelin": 1}, "shark")),
            ("last_fish at zero rolls", GameState(0, base, "capelin")),
            ("missing last_fish", GameState(1, {**base, "capelin": 1}, None)),
            ("last_fish count zero", GameState(1, {**base, "tuna": 1}, "capelin")),
            ("sum mismatch", GameState(2, {**base, "capelin": 1}, "capelin")),
            ("negative count", GameState(0, {**base, "capelin": -1, "anchovy": 1}, None)),
            ("unknown species", GameState(1, {**base, "capelin": 1, "shark": 0}, "capelin")),
            ("missing species", GameState(
                1, {k: (1 if k == "capelin" else 0) for k in base if k != "tuna"},
                "capelin",
            )),
            ("bool count", GameState(1, {**base, "capelin": True}, "capelin")),
            ("bool total", GameState(True, {**base, "capelin": 1}, "capelin")),
            ("not a state", object()),
        ]
        for name, bad_state in cases:
            with self.subTest(case=name):
                with self.assertRaises(ValueError):
                    gacha.restore(bad_state)  # type: ignore[arg-type]
                self.assertEqual(gacha.snapshot(), before)

    def test_pool_by_id(self):
        pool = GachaPool(FISH_POOL)
        self.assertEqual(pool.by_id("goldfish").name, "Золотая рыбка")
        self.assertIsNone(pool.by_id("shark"))
        self.assertIsNone(pool.by_id(None))


class DomainIsolationTests(unittest.TestCase):
    def test_domain_import_does_not_load_tkinter(self):
        project_root = Path(__file__).resolve().parents[1]
        code = (
            "import sys, penguin_gacha, penguin_gacha.gacha, penguin_gacha.storage; "
            "sys.exit(1 if 'tkinter' in sys.modules else 0)"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)


class CollectionTests(unittest.TestCase):
    def test_pull_updates_collection(self):
        gacha = Gacha(FixedRng(0.0, 0.25, 0.97))
        self.assertEqual(gacha.pull().id, "capelin")
        self.assertEqual(gacha.pull().id, "anchovy")
        self.assertEqual(gacha.pull().id, "goldfish")

        self.assertEqual(gacha.collection.total_rolls, 3)
        counts = gacha.collection.counts()
        self.assertEqual(counts["capelin"], 1)
        self.assertEqual(counts["anchovy"], 1)
        self.assertEqual(counts["goldfish"], 1)
        self.assertEqual(sum(counts.values()), 3)
        for species_id in ("herring", "mackerel", "sprat", "salmon", "tuna"):
            self.assertEqual(counts[species_id], 0)

    def test_repeated_species_accumulate(self):
        gacha = Gacha(FixedRng(0.0, 0.0, 0.0))
        for _ in range(3):
            self.assertEqual(gacha.pull().id, "capelin")
        self.assertEqual(gacha.collection.count("capelin"), 3)
        self.assertEqual(gacha.collection.total_rolls, 3)
        self.assertEqual(sum(gacha.collection.counts().values()), 3)

    def test_counts_returns_copy(self):
        gacha = Gacha(FixedRng(0.0))
        gacha.pull()
        counts = gacha.collection.counts()
        counts["capelin"] = 999
        self.assertEqual(gacha.collection.count("capelin"), 1)

    def test_unknown_species_is_rejected(self):
        gacha = Gacha(FixedRng(0.0))
        unknown = FishSpecies("shark", "Акула", Rarity.RARE, 1)
        with self.assertRaisesRegex(ValueError, "нет в пуле"):
            gacha.collection.add(unknown)
        self.assertEqual(gacha.collection.total_rolls, 0)


if __name__ == "__main__":
    unittest.main()
