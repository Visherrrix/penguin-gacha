# -*- coding: utf-8 -*-
"""Сохранение прогресса в JSON и троттлинг автосохранения."""
from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from .gacha import FISH_POOL, GameState

SAVE_VERSION = 1
CORRUPT_WARNING = "Сохранение повреждено — начата новая игра"
SAVE_ERROR_MESSAGE = "Не удалось сохранить прогресс"

_REQUIRED_KEYS = {"version", "total_rolls", "last_fish", "counts"}
_FISH_IDS = frozenset(species.id for species in FISH_POOL)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SAVE_PATH = _PROJECT_ROOT / "saves" / "save.json"


def default_save_path() -> Path:
    return DEFAULT_SAVE_PATH


@dataclass(frozen=True)
class LoadResult:
    state: GameState | None
    warning: str | None = None


def parse_state(raw: object) -> GameState:
    """Проверить структуру JSON и вернуть состояние игры.

    При любом несоответствии формату выбрасывает ValueError.
    """
    if not isinstance(raw, dict):
        raise ValueError("Ожидался JSON-объект.")
    if set(raw.keys()) != _REQUIRED_KEYS:
        raise ValueError("Неверный набор полей сохранения.")

    version = raw["version"]
    if type(version) is not int or version != SAVE_VERSION:
        raise ValueError("Неподдерживаемая версия сохранения.")

    total_rolls = raw["total_rolls"]
    if type(total_rolls) is not int or total_rolls < 0:
        raise ValueError("total_rolls должен быть целым неотрицательным числом.")

    counts_raw = raw["counts"]
    if not isinstance(counts_raw, dict) or set(counts_raw.keys()) != _FISH_IDS:
        raise ValueError("counts должен содержать ровно все 8 известных видов.")

    counts: dict[str, int] = {}
    for species in FISH_POOL:
        value = counts_raw[species.id]
        if type(value) is not int or value < 0:
            raise ValueError(
                f"Счётчик вида {species.id!r} должен быть целым неотрицательным числом."
            )
        counts[species.id] = value

    if sum(counts.values()) != total_rolls:
        raise ValueError("Сумма счётчиков не равна total_rolls.")

    last_fish = raw["last_fish"]
    if last_fish is not None:
        if not isinstance(last_fish, str) or last_fish not in _FISH_IDS:
            raise ValueError("last_fish должен быть null или id известного вида.")

    if total_rolls == 0:
        if last_fish is not None:
            raise ValueError("При нуле круток last_fish должен быть null.")
    else:
        if last_fish is None:
            raise ValueError("При ненулевом числе круток last_fish обязателен.")
        if counts[last_fish] <= 0:
            raise ValueError("Счётчик last_fish должен быть больше 0.")

    return GameState(total_rolls=total_rolls, counts=counts, last_fish=last_fish)


def state_to_dict(state: GameState) -> dict[str, object]:
    counts = {species.id: state.counts[species.id] for species in FISH_POOL}
    return {
        "version": SAVE_VERSION,
        "total_rolls": state.total_rolls,
        "last_fish": state.last_fish,
        "counts": counts,
    }


class SaveStore:
    """Чтение и атомарная запись save.json по заданному пути."""

    def __init__(self, path: str | os.PathLike[str] | None = None,
                 now: Callable[[], datetime] | None = None) -> None:
        self.path = Path(path) if path is not None else default_save_path()
        self._now = now if now is not None else datetime.now

    def load(self) -> LoadResult:
        if not self.path.exists():
            return LoadResult(state=None, warning=None)
        try:
            raw_text = self.path.read_text(encoding="utf-8")
            raw = json.loads(raw_text)
            state = parse_state(raw)
        except (OSError, UnicodeError, ValueError, RecursionError):
            self._backup_corrupt()
            return LoadResult(state=None, warning=CORRUPT_WARNING)
        return LoadResult(state=state, warning=None)

    def save(self, state: GameState) -> None:
        data = state_to_dict(state)
        parse_state(data)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_name(self.path.name + ".tmp")
        try:
            with tmp_path.open("w", encoding="utf-8", newline="\n") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self.path)
        except OSError:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def _backup_corrupt(self) -> Path | None:
        stamp = self._now().strftime("%Y%m%d-%H%M%S")
        base_name = f"{self.path.name}.bak-{stamp}"
        suffix = 0
        while True:
            name = base_name if suffix == 0 else f"{base_name}-{suffix}"
            candidate = self.path.with_name(name)
            if candidate.exists():
                suffix += 1
                continue
            try:
                self.path.rename(candidate)
                return candidate
            except FileExistsError:
                suffix += 1
                continue
            except OSError:
                return None


class AutoSaver:
    """Автосохранение после изменений не чаще interval секунд.

    Первое изменение сохраняется сразу. Последующие изменения в пределах
    интервала откладываются в один таймер; таймер срабатывает один раз, в том
    числе при простое. После ошибки записи повторная попытка происходит только
    при следующем изменении или при закрытии.
    """

    def __init__(
        self,
        save_state: Callable[[], None],
        *,
        schedule: Callable[[int, Callable[[], None]], object],
        cancel: Callable[[object], None],
        interval: float = 3.0,
        now: Callable[[], float] = time.monotonic,
        on_error: Callable[[], None] | None = None,
        on_success: Callable[[], None] | None = None,
    ) -> None:
        if interval <= 0:
            raise ValueError("Интервал автосохранения должен быть больше 0.")
        self._save_state = save_state
        self._schedule = schedule
        self._cancel = cancel
        self._interval = float(interval)
        self._now = now
        self._on_error = on_error
        self._on_success = on_success
        self._dirty = False
        self._last_attempt: float | None = None
        self._timer: object | None = None
        self._failure_reported = False

    @property
    def dirty(self) -> bool:
        return self._dirty

    @property
    def has_timer(self) -> bool:
        return self._timer is not None

    def notify_change(self) -> None:
        self._dirty = True
        if self._last_attempt is None:
            self._attempt()
            return
        elapsed = self._now() - self._last_attempt
        if elapsed >= self._interval:
            self._cancel_pending_timer()
            self._attempt()
        elif self._timer is None:
            delay_ms = max(1, math.ceil((self._interval - elapsed) * 1000))
            self._timer = self._schedule(delay_ms, self._on_timer)

    def _cancel_pending_timer(self) -> None:
        if self._timer is not None:
            token, self._timer = self._timer, None
            self._cancel(token)

    def _on_timer(self) -> None:
        self._timer = None
        if not self._dirty:
            return
        self._attempt()

    def _attempt(self) -> None:
        self._last_attempt = self._now()
        try:
            self._save_state()
        except OSError:
            self._dirty = True
            if not self._failure_reported:
                self._failure_reported = True
                if self._on_error is not None:
                    self._on_error()
        else:
            self._dirty = False
            self._failure_reported = False
            if self._on_success is not None:
                self._on_success()

    def flush(self) -> None:
        """Записать несохранённое состояние прямо сейчас (закрытие окна)."""
        self._cancel_pending_timer()
        if self._dirty:
            self._attempt()
