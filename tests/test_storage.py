# -*- coding: utf-8 -*-
import json
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest import mock

from penguin_gacha.gacha import FISH_POOL, GameState
from penguin_gacha.storage import (
    CORRUPT_WARNING,
    DEFAULT_SAVE_PATH,
    SAVE_ERROR_MESSAGE,
    SAVE_VERSION,
    AutoSaver,
    LoadResult,
    SaveStore,
    default_save_path,
    parse_state,
    state_to_dict,
)


def fresh_counts() -> dict[str, int]:
    return {species.id: 0 for species in FISH_POOL}


def fresh_state() -> GameState:
    return GameState(total_rolls=0, counts=fresh_counts(), last_fish=None)


def sample_state() -> GameState:
    counts = fresh_counts()
    counts.update(
        capelin=4, anchovy=2, herring=1, mackerel=1,
        sprat=1, salmon=1, tuna=1, goldfish=1,
    )
    return GameState(total_rolls=12, counts=counts, last_fish="goldfish")


def valid_payload() -> dict:
    return deepcopy(state_to_dict(sample_state()))


class DefaultPathTests(unittest.TestCase):
    def test_default_path_is_project_saves_save_json(self):
        project_root = Path(__file__).resolve().parents[1]
        expected = project_root / "saves" / "save.json"
        self.assertEqual(DEFAULT_SAVE_PATH, expected)
        self.assertEqual(default_save_path(), expected)
        self.assertEqual(SaveStore().path, expected)


class SaveStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp_dir = Path(self._tmp.name)
        self.path = self.tmp_dir / "saves" / "save.json"
        self.store = SaveStore(self.path)

    def test_missing_file_is_fresh_without_creating_anything(self):
        result = self.store.load()
        self.assertIsNone(result.state)
        self.assertIsNone(result.warning)
        self.assertFalse(self.path.exists())
        self.assertFalse(self.path.parent.exists())

    def test_save_creates_directory_and_expected_json(self):
        self.store.save(sample_state())
        self.assertTrue(self.path.exists())
        self.assertFalse(self.path.with_name("save.json.tmp").exists())

        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data, valid_payload())
        self.assertEqual(data["version"], SAVE_VERSION)
        self.assertEqual(set(data["counts"]), {s.id for s in FISH_POOL})

    def test_roundtrip(self):
        state = sample_state()
        self.store.save(state)
        result = self.store.load()
        self.assertTrue(isinstance(result, LoadResult))
        self.assertIsNone(result.warning)
        self.assertEqual(result.state, state)

    def test_fresh_state_roundtrip(self):
        state = fresh_state()
        self.store.save(state)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["total_rolls"], 0)
        self.assertIsNone(data["last_fish"])
        result = self.store.load()
        self.assertEqual(result.state, state)
        self.assertIsNone(result.warning)

    def test_save_failure_keeps_old_file_and_removes_tmp(self):
        self.store.save(sample_state())
        old_text = self.path.read_text(encoding="utf-8")
        new_counts = fresh_counts()
        new_counts["capelin"] = 1
        new_state = GameState(total_rolls=1, counts=new_counts, last_fish="capelin")
        tmp_path = self.path.with_name("save.json.tmp")

        with mock.patch("penguin_gacha.storage.os.replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                self.store.save(new_state)

        self.assertEqual(self.path.read_text(encoding="utf-8"), old_text)
        self.assertFalse(tmp_path.exists())

    def test_save_into_unwritable_place_raises_os_error(self):
        blocker = self.tmp_dir / "not_a_dir"
        blocker.write_text("file", encoding="utf-8")
        store = SaveStore(blocker / "save.json")
        with self.assertRaises(OSError):
            store.save(sample_state())


class CorruptSaveTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp_dir = Path(self._tmp.name)
        self.fixed_now = datetime(2026, 12, 15, 14, 30, 5)

    def _paths(self, name: str) -> tuple[Path, Path]:
        base = self.tmp_dir / name
        return base / "saves" / "save.json", base / "saves"

    def _write_corrupt(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_each_corrupt_variant_is_backed_up_and_starts_fresh(self):
        cases: list[tuple[str, str]] = []

        def add_dict_case(name: str, mutate) -> None:
            payload = valid_payload()
            mutate(payload)
            cases.append((name, json.dumps(payload, ensure_ascii=False)))

        cases.append(("invalid_json", "{not json"))
        cases.append(("empty_file", ""))
        cases.append(("json_list", "[]"))
        cases.append(("json_null", "null"))
        cases.append(("deep_nesting", "[" * 5000 + "]" * 5000))
        add_dict_case("missing_field", lambda p: p.pop("counts"))
        add_dict_case("extra_field", lambda p: p.update(extra=1))
        add_dict_case("version_2", lambda p: p.update(version=2))
        add_dict_case("version_bool", lambda p: p.update(version=True))
        add_dict_case("version_float", lambda p: p.update(version=1.0))
        add_dict_case("total_negative", lambda p: p.update(total_rolls=-1))
        add_dict_case("total_float", lambda p: p.update(total_rolls=12.0))
        add_dict_case(
            "total_bool",
            lambda p: p.update(
                total_rolls=True,
                last_fish="capelin",
                counts={**fresh_counts(), "capelin": 1},
            ),
        )
        add_dict_case("total_string", lambda p: p.update(total_rolls="12"))
        add_dict_case(
            "counts_missing_species",
            lambda p: p["counts"].pop("tuna"),
        )
        add_dict_case(
            "counts_unknown_species",
            lambda p: p["counts"].update(shark=0),
        )
        add_dict_case(
            "counts_negative",
            lambda p: p["counts"].update(capelin=-1, anchovy=7),
        )
        add_dict_case(
            "counts_float",
            lambda p: p["counts"].update(capelin=4.0),
        )
        add_dict_case(
            "counts_bool",
            lambda p: p.update(
                total_rolls=1,
                last_fish="capelin",
                counts={**fresh_counts(), "capelin": True},
            ),
        )
        add_dict_case("counts_not_dict", lambda p: p.update(counts=[]))
        add_dict_case("sum_mismatch", lambda p: p.update(total_rolls=13))
        add_dict_case("last_fish_unknown", lambda p: p.update(last_fish="shark"))
        add_dict_case("last_fish_int", lambda p: p.update(last_fish=5))
        add_dict_case(
            "zero_rolls_with_last_fish",
            lambda p: p.update(
                total_rolls=0,
                last_fish="capelin",
                counts=fresh_counts(),
            ),
        )
        add_dict_case("nonzero_rolls_without_last_fish", lambda p: p.update(last_fish=None))
        add_dict_case(
            "last_fish_count_zero",
            lambda p: p.update(
                total_rolls=1,
                last_fish="goldfish",
                counts={**fresh_counts(), "capelin": 1},
            ),
        )

        for name, raw_text in cases:
            with self.subTest(case=name):
                path, saves_dir = self._paths(name)
                self._write_corrupt(path, raw_text)
                store = SaveStore(path, now=lambda: self.fixed_now)

                result = store.load()

                self.assertIsNone(result.state)
                self.assertEqual(result.warning, CORRUPT_WARNING)
                self.assertFalse(path.exists())
                backup = saves_dir / "save.json.bak-20261215-143005"
                self.assertTrue(backup.exists())
                self.assertEqual(backup.read_text(encoding="utf-8"), raw_text)
                self.assertEqual(
                    sorted(p.name for p in saves_dir.iterdir()),
                    [backup.name],
                )

    def test_invalid_utf8_is_corrupt_and_backed_up(self):
        path, saves_dir = self._paths("bad_utf8")
        raw_bytes = b"\xff\xfe\x00{bad"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw_bytes)
        store = SaveStore(path, now=lambda: self.fixed_now)

        result = store.load()

        self.assertIsNone(result.state)
        self.assertEqual(result.warning, CORRUPT_WARNING)
        self.assertFalse(path.exists())
        backup = saves_dir / "save.json.bak-20261215-143005"
        self.assertTrue(backup.exists())
        self.assertEqual(backup.read_bytes(), raw_bytes)

    def test_backup_name_collision_adds_suffix(self):
        path, saves_dir = self._paths("collision")
        store = SaveStore(path, now=lambda: self.fixed_now)

        for index, text in enumerate(("bad-one", "bad-two", "bad-three")):
            self._write_corrupt(path, text)
            result = store.load()
            self.assertEqual(result.warning, CORRUPT_WARNING)
            expected_name = (
                "save.json.bak-20261215-143005"
                if index == 0
                else f"save.json.bak-20261215-143005-{index}"
            )
            backup = saves_dir / expected_name
            self.assertTrue(backup.exists(), msg=expected_name)
            self.assertEqual(backup.read_text(encoding="utf-8"), text)

    def test_backup_failure_still_returns_warning_and_keeps_file(self):
        path, saves_dir = self._paths("rename_fail")
        self._write_corrupt(path, "{broken")
        store = SaveStore(path, now=lambda: self.fixed_now)

        with mock.patch.object(Path, "rename", side_effect=OSError("denied")):
            result = store.load()

        self.assertIsNone(result.state)
        self.assertEqual(result.warning, CORRUPT_WARNING)
        self.assertTrue(path.exists())
        self.assertEqual(path.read_text(encoding="utf-8"), "{broken")
        self.assertEqual(list(saves_dir.glob("*.bak-*")), [])


class ParseStateTests(unittest.TestCase):
    def test_parse_valid_payload(self):
        state = parse_state(valid_payload())
        self.assertEqual(state, sample_state())

    def test_state_to_dict_uses_pool_order(self):
        data = state_to_dict(sample_state())
        self.assertEqual(list(data["counts"].keys()), [s.id for s in FISH_POOL])


class FakeClock:
    def __init__(self) -> None:
        self.value = 0.0

    def __call__(self) -> float:
        return self.value


class FakeScheduler:
    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self._timers: dict[int, tuple[float, object]] = {}
        self._next_token = 1

    def schedule(self, delay_ms: int, callback) -> int:
        token = self._next_token
        self._next_token += 1
        self._timers[token] = (self.clock.value + delay_ms / 1000.0, callback)
        return token

    def cancel(self, token: int) -> None:
        self._timers.pop(token, None)

    @property
    def pending(self) -> int:
        return len(self._timers)

    def advance(self, seconds: float) -> None:
        target = self.clock.value + seconds
        while True:
            due = sorted(
                (when, token)
                for token, (when, _) in self._timers.items()
                if when <= target
            )
            if not due:
                break
            when, token = due[0]
            self.clock.value = when
            _, callback = self._timers.pop(token)
            callback()
        self.clock.value = target


class AutoSaverHarness:
    def __init__(self, interval: float = 3.0) -> None:
        self.clock = FakeClock()
        self.scheduler = FakeScheduler(self.clock)
        self.value = 0
        self.calls: list[tuple[float, int]] = []
        self.errors = 0
        self.successes = 0
        self.fail_next = 0
        self.always_fail = False
        self.saver = AutoSaver(
            self._save,
            schedule=self.scheduler.schedule,
            cancel=self.scheduler.cancel,
            interval=interval,
            now=self.clock,
            on_error=self._on_error,
            on_success=self._on_success,
        )

    def _save(self) -> None:
        self.calls.append((self.clock.value, self.value))
        if self.always_fail:
            raise OSError("disk")
        if self.fail_next > 0:
            self.fail_next -= 1
            raise OSError("disk")

    def _on_error(self) -> None:
        self.errors += 1

    def _on_success(self) -> None:
        self.successes += 1

    def change(self) -> None:
        self.value += 1
        self.saver.notify_change()

    def advance(self, seconds: float) -> None:
        self.scheduler.advance(seconds)


class AutoSaverTests(unittest.TestCase):
    def test_first_change_saves_immediately(self):
        h = AutoSaverHarness()
        h.change()
        self.assertEqual(h.calls, [(0.0, 1)])
        self.assertFalse(h.saver.dirty)
        self.assertEqual(h.scheduler.pending, 0)
        self.assertEqual(h.successes, 1)
        self.assertEqual(h.errors, 0)

        h.advance(10)
        self.assertEqual(h.calls, [(0.0, 1)])

    def test_three_changes_in_one_second_coalesce_and_idle_timer_fires_once(self):
        h = AutoSaverHarness()
        h.change()
        self.assertEqual(h.calls, [(0.0, 1)])
        self.assertEqual(h.scheduler.pending, 0)

        h.advance(0.5)
        h.change()
        self.assertEqual(h.calls, [(0.0, 1)])
        self.assertEqual(h.scheduler.pending, 1)

        h.advance(0.5)  # t = 1.0
        h.change()
        self.assertEqual(h.calls, [(0.0, 1)])
        self.assertEqual(h.scheduler.pending, 1)

        h.advance(1.99)  # t = 2.99
        self.assertEqual(h.calls, [(0.0, 1)])

        h.advance(0.01)  # t = 3.0, таймер срабатывает сам при простое
        self.assertEqual(h.calls, [(0.0, 1), (3.0, 3)])
        self.assertFalse(h.saver.dirty)
        self.assertEqual(h.scheduler.pending, 0)

        h.advance(100)
        self.assertEqual(h.calls, [(0.0, 1), (3.0, 3)])
        self.assertEqual(h.errors, 0)
        self.assertEqual(h.successes, 2)

    def test_change_within_interval_after_idle_save_schedules_timer(self):
        h = AutoSaverHarness()
        h.change()
        h.advance(1.0)
        h.change()
        h.advance(2.0)  # t = 3.0
        self.assertEqual(h.calls, [(0.0, 1), (3.0, 2)])

        h.advance(1.0)  # t = 4.0
        h.change()
        self.assertEqual(h.calls, [(0.0, 1), (3.0, 2)])
        self.assertEqual(h.scheduler.pending, 1)

        h.advance(2.0)  # t = 6.0
        self.assertEqual(h.calls, [(0.0, 1), (3.0, 2), (6.0, 3)])

    def test_delay_rounds_up_so_interval_never_shortens(self):
        h = AutoSaverHarness()
        h.change()
        h.advance(0.0006)
        h.change()
        h.advance(10)
        self.assertEqual(len(h.calls), 2)
        gap = h.calls[1][0] - h.calls[0][0]
        self.assertGreaterEqual(gap, 3.0 - 1e-9)

    def test_change_after_interval_saves_immediately(self):
        h = AutoSaverHarness()
        h.change()
        h.advance(3.0)
        h.change()
        self.assertEqual(h.calls, [(0.0, 1), (3.0, 2)])
        self.assertFalse(h.saver.dirty)
        self.assertEqual(h.scheduler.pending, 0)

    def test_error_reported_once_per_failure_streak_without_idle_retries(self):
        h = AutoSaverHarness()
        h.always_fail = True

        h.change()  # t = 0, первая попытка сразу
        self.assertEqual(h.calls, [(0.0, 1)])
        self.assertTrue(h.saver.dirty)
        self.assertEqual(h.errors, 1)
        self.assertEqual(h.scheduler.pending, 0)

        h.advance(10)
        self.assertEqual(h.calls, [(0.0, 1)])
        self.assertEqual(h.errors, 1)

        h.change()  # t = 10, действий пользователя возобновились
        self.assertEqual(h.calls, [(0.0, 1), (10.0, 2)])
        self.assertEqual(h.errors, 1)
        self.assertTrue(h.saver.dirty)
        self.assertEqual(h.scheduler.pending, 0)

        h.advance(10)
        self.assertEqual(h.calls, [(0.0, 1), (10.0, 2)])

        h.always_fail = False
        h.change()  # t = 20, успешная запись
        self.assertEqual(h.calls, [(0.0, 1), (10.0, 2), (20.0, 3)])
        self.assertEqual(h.successes, 1)
        self.assertFalse(h.saver.dirty)

        h.always_fail = True
        h.advance(3.0)
        h.change()  # t = 23, новая серия ошибок — новое окно
        self.assertEqual(h.calls[-1], (23.0, 4))
        self.assertEqual(h.errors, 2)
        self.assertTrue(h.saver.dirty)

    def test_retry_after_failure_is_scheduled_by_next_change(self):
        h = AutoSaverHarness()
        h.always_fail = True

        h.change()  # t = 0, ошибка
        self.assertEqual(h.calls, [(0.0, 1)])
        self.assertEqual(h.errors, 1)
        self.assertEqual(h.scheduler.pending, 0)

        h.advance(1.0)
        h.change()  # t = 1, таймер на t = 3
        self.assertEqual(h.calls, [(0.0, 1)])
        self.assertEqual(h.scheduler.pending, 1)

        h.advance(1.9)  # t = 2.9
        self.assertEqual(h.calls, [(0.0, 1)])

        h.advance(0.1)  # t = 3.0
        self.assertEqual(h.calls, [(0.0, 1), (3.0, 2)])
        self.assertEqual(h.errors, 1)
        self.assertTrue(h.saver.dirty)
        self.assertEqual(h.scheduler.pending, 0)

        h.advance(10)
        self.assertEqual(h.calls, [(0.0, 1), (3.0, 2)])
        self.assertEqual(h.errors, 1)

        h.always_fail = False
        h.change()  # t = 13, прошло больше 3 секунд с попытки
        self.assertEqual(h.calls[-1], (13.0, 3))
        self.assertTrue(h.saver.dirty is False)
        self.assertEqual(h.successes, 1)

    def test_flush_saves_immediately_and_cancels_timer(self):
        h = AutoSaverHarness()
        h.change()
        self.assertEqual(h.calls, [(0.0, 1)])

        h.advance(0.5)
        h.change()
        self.assertEqual(h.scheduler.pending, 1)

        h.advance(0.5)  # t = 1.0
        h.saver.flush()
        self.assertEqual(h.calls, [(0.0, 1), (1.0, 2)])
        self.assertFalse(h.saver.dirty)
        self.assertEqual(h.scheduler.pending, 0)

        h.advance(10)
        self.assertEqual(h.calls, [(0.0, 1), (1.0, 2)])

        h.saver.flush()
        self.assertEqual(h.calls, [(0.0, 1), (1.0, 2)])

    def test_flush_without_changes_does_nothing(self):
        h = AutoSaverHarness()
        h.saver.flush()
        self.assertEqual(h.calls, [])
        self.assertFalse(h.saver.dirty)

    def test_flush_retries_failed_save_once_immediately(self):
        h = AutoSaverHarness()
        h.always_fail = True
        h.change()  # t = 0, ошибка
        self.assertEqual(h.calls, [(0.0, 1)])
        self.assertEqual(h.errors, 1)

        h.advance(0.5)
        h.always_fail = False
        h.saver.flush()  # закрытие окна: пробуем сразу, не ждём 3 секунды
        self.assertEqual(h.calls, [(0.0, 1), (0.5, 1)])
        self.assertFalse(h.saver.dirty)
        self.assertEqual(h.successes, 1)
        self.assertEqual(h.errors, 1)

    def test_flush_failure_does_not_repeat_error_window_in_same_streak(self):
        h = AutoSaverHarness()
        h.always_fail = True
        h.change()  # t = 0
        self.assertEqual(h.errors, 1)

        h.advance(0.5)
        h.saver.flush()
        self.assertEqual(h.calls, [(0.0, 1), (0.5, 1)])
        self.assertEqual(h.errors, 1)
        self.assertTrue(h.saver.dirty)
        self.assertEqual(h.scheduler.pending, 0)

    def test_interval_must_be_positive(self):
        for bad in (0, -1):
            with self.subTest(interval=bad):
                with self.assertRaises(ValueError):
                    AutoSaver(
                        lambda: None,
                        schedule=lambda delay, cb: 1,
                        cancel=lambda token: None,
                        interval=bad,
                    )

    def test_error_message_constant(self):
        self.assertEqual(SAVE_ERROR_MESSAGE, "Не удалось сохранить прогресс")


if __name__ == "__main__":
    unittest.main()
