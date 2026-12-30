"""Recognize, merge and store dropouts."""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, MAX_DROPOUT, MERGE_WINDOW, WISA_CONNECTED

CAUSE_WISA = "wisa_link"
CAUSE_NETWORK = "network"
CAUSE_MANUAL = "manual"
CAUSES = [CAUSE_WISA, CAUSE_NETWORK, CAUSE_MANUAL]

_KEEP = timedelta(days=180)
_KEEP_COUNT = 1000


class DropoutTracker:
    """Turn state changes into a list of dropouts."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Initialize the tracker."""
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry_id}")
        self.dropouts: list[dict[str, Any]] = []
        self._open: dict[str, datetime] = {}
        self._was_connected = False
        self._listeners: list[Callable[[str, dict[str, Any]], None]] = []

    async def async_load(self) -> None:
        """Load the stored dropouts."""
        if data := await self._store.async_load():
            self.dropouts = data["dropouts"]

    async def async_save(self) -> None:
        """Write to disk now."""
        await self._store.async_save(self._as_dict())

    async def async_remove(self) -> None:
        """Delete the stored dropouts."""
        await self._store.async_remove()

    @callback
    def _as_dict(self) -> dict[str, Any]:
        return {"dropouts": self.dropouts}

    @callback
    def async_add_listener(
        self, listener: Callable[[str, dict[str, Any]], None]
    ) -> Callable[[], None]:
        """Call back with (cause, dropout) for every recorded signal."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @property
    def last(self) -> dict[str, Any] | None:
        """Return the latest dropout."""
        return self.dropouts[-1] if self.dropouts else None

    @property
    def today(self) -> int:
        """Return the number of dropouts that started today, local time."""
        midnight = dt_util.start_of_local_day()
        return sum(
            dt_util.parse_datetime(d["start"], raise_on_error=True) >= midnight
            for d in self.dropouts
        )

    @callback
    def update(self, *, wisa_in_use: bool, wisa_state: int | None) -> None:
        """Handle a fresh state of a speaker that can be reached.

        ``wisa_in_use`` means that the speaker is on with the WiSA input.
        """
        now = dt_util.utcnow()
        if start := self._open.pop(CAUSE_NETWORK, None):
            self._record(CAUSE_NETWORK, start, now)
        if not wisa_in_use:
            # Switched off or to another input: a link that ends here is normal.
            self._open.pop(CAUSE_WISA, None)
            self._was_connected = False
        elif wisa_state == WISA_CONNECTED:
            if start := self._open.pop(CAUSE_WISA, None):
                self._record(CAUSE_WISA, start, now)
            self._was_connected = True
        elif wisa_state is not None and self._was_connected:
            self._open.setdefault(CAUSE_WISA, now)

    @callback
    def network_lost(self, *, wisa_in_use: bool, since: datetime) -> None:
        """Handle a speaker that stopped answering."""
        if wisa_in_use:
            self._open.setdefault(CAUSE_NETWORK, since)

    @callback
    def mark(self) -> None:
        """Record a dropout that someone heard."""
        now = dt_util.utcnow()
        self._record(CAUSE_MANUAL, now, now)

    @callback
    def _record(self, cause: str, start: datetime, end: datetime) -> None:
        if end - start > MAX_DROPOUT:
            return
        duration = None if cause == CAUSE_MANUAL else (end - start).total_seconds()
        dropout = self.last
        if (
            dropout
            and cause not in dropout["causes"]
            and self._near(dropout, start, end)
        ):
            dropout["causes"].append(cause)
            dropout["start"] = min(dropout["start"], start.isoformat())
            dropout["end"] = max(dropout["end"], end.isoformat())
        else:
            dropout = {
                "start": start.isoformat(),
                "end": end.isoformat(),
                "causes": [cause],
                "duration": None,
            }
            self.dropouts.append(dropout)
        if duration is not None:
            dropout["duration"] = round(max(dropout["duration"] or 0, duration), 1)
        oldest = (dt_util.utcnow() - _KEEP).isoformat()
        self.dropouts = [d for d in self.dropouts if d["start"] >= oldest][
            -_KEEP_COUNT:
        ]
        self._store.async_delay_save(self._as_dict, 1)
        for listener in list(self._listeners):
            listener(cause, dropout)

    @staticmethod
    def _near(dropout: dict[str, Any], start: datetime, end: datetime) -> bool:
        last_start = dt_util.parse_datetime(dropout["start"], raise_on_error=True)
        last_end = dt_util.parse_datetime(dropout["end"], raise_on_error=True)
        return start <= last_end + MERGE_WINDOW and end >= last_start - MERGE_WINDOW
