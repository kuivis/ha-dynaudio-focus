"""Keep the state of one speaker up to date."""

import asyncio
from collections import Counter
from datetime import datetime
import logging
from time import monotonic
from typing import Any, override

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    FocusApiError,
    FocusClient,
    FocusConnectionError,
    FocusError,
    FocusPathError,
    Node,
    unwrap,
)
from .const import (
    CONF_WISA_STATE_PATH,
    DOMAIN,
    INPUT_STREAMING,
    INPUT_WISA,
    INTERVAL_EVENTS,
    INTERVAL_FAST,
    INTERVAL_OFFLINE,
    INTERVAL_POLLING,
    INTERVAL_WATCH,
    PATH_DIRAC_ENABLED,
    PATH_DIRAC_PROFILE,
    PATH_DIRAC_PROFILES,
    PATH_INPUT,
    PATH_MASTER_MODE,
    PATH_MUTE,
    PATH_PLAY_TIME,
    PATH_PLAYER,
    PATH_POWER,
    PATH_SETTINGS,
    PATH_SETTINGS_MASTER,
    PATH_VOLUME,
    SETTINGS_INTERVAL_SECONDS,
)
from .dropouts import DropoutTracker

_LOGGER = logging.getLogger(__name__)

EVENT_RETRY_SECONDS = 5
EVENT_RETRY_MAX_SECONDS = 300

type FocusConfigEntry = ConfigEntry[FocusCoordinator]


class FocusCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Hold the plain value of every known path of the speaker."""

    config_entry: FocusConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: FocusConfigEntry,
        client: FocusClient,
        tracker: DropoutTracker,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=INTERVAL_POLLING,
            request_refresh_debouncer=Debouncer(
                hass, _LOGGER, cooldown=1.0, immediate=False
            ),
        )
        self.client = client
        self.tracker = tracker
        self.wisa_path: str | None = entry.options.get(CONF_WISA_STATE_PATH) or None
        self.live_paths = [
            PATH_POWER,
            PATH_INPUT,
            PATH_VOLUME,
            PATH_MUTE,
            PATH_PLAYER,
            PATH_MASTER_MODE,
            PATH_DIRAC_PROFILE,
            PATH_DIRAC_ENABLED,
        ]
        if self.wisa_path:
            self.live_paths.append(self.wisa_path)
        self._queue: tuple[str, list[str]] | None = None
        self.events_connected = False
        self.events_by_path: Counter[str] = Counter()
        self._events_missed = 0
        self._changed_at: dict[str, float] = {}
        self._missing: set[str] = set()
        self._settings_read_at: float | None = None
        self.play_time_updated_at: datetime | None = None

    # State

    def value(self, path: str) -> Any:
        """Return the plain value of a path."""
        return self.data.get(path) if self.data else None

    @property
    def is_on(self) -> bool:
        """Return whether the speaker is on."""
        power = self.value(PATH_POWER)
        return isinstance(power, dict) and power.get("target") == "online"

    @property
    def wisa_in_use(self) -> bool:
        """Return whether the speaker is on and plays the WiSA input."""
        return self.is_on and self.value(PATH_INPUT) == INPUT_WISA

    @property
    def wisa_state(self) -> int | None:
        """Return the WiSA link state, if its path is known."""
        state = self.value(self.wisa_path) if self.wisa_path else None
        return state if isinstance(state, int) else None

    @property
    def events_received(self) -> int:
        """Return the number of changes that arrived as events."""
        return self.events_by_path.total()

    @property
    def dirac_profiles(self) -> dict[int, str]:
        """Return the saved Dirac Live profiles by slot number."""
        return self.value(PATH_DIRAC_PROFILES) or {}

    @property
    def events_work(self) -> bool:
        """Return whether changes can be trusted to arrive as events."""
        return self.events_connected and (
            self.events_received > 0 or self._events_missed < 2
        )

    # Polling

    @override
    async def _async_update_data(self) -> dict[str, Any]:
        began = monotonic()
        began_at = dt_util.utcnow()
        try:
            try:
                fresh = await self._read()
            except FocusConnectionError:
                # One lost request is not an outage.
                await asyncio.sleep(1)
                fresh = await self._read()
        except FocusError as err:
            self.update_interval = INTERVAL_OFFLINE
            if isinstance(err, FocusConnectionError):
                self.tracker.network_lost(wisa_in_use=self.wisa_in_use, since=began_at)
            raise UpdateFailed(str(err)) from err

        old = self.data or {}
        for path in self.live_paths:
            if self._changed_at.get(path, 0) >= began:
                # An event or a command was faster than this poll.
                fresh[path] = old.get(path)
            elif self.events_connected and path in old and fresh.get(path) != old[path]:
                self._events_missed += 1
        self.data = {**old, **fresh}
        self._track()
        self.update_interval = self._interval()
        return self.data

    def _interval(self) -> Any:
        if self.wisa_path and self.wisa_in_use and not self.events_work:
            # A dropout lasts about ten seconds, so look often.
            return INTERVAL_FAST
        if (
            self.wisa_in_use
            and self.value(PATH_MASTER_MODE) is not None
            and not (self.events_work and self.events_by_path[PATH_MASTER_MODE])
        ):
            return INTERVAL_WATCH
        if self.events_work:
            return INTERVAL_EVENTS
        return INTERVAL_POLLING

    async def _read(self) -> dict[str, Any]:
        fresh: dict[str, Any] = {}
        for path in self.live_paths:
            if path in self._missing:
                continue
            try:
                fresh[path] = (await self.client.get_node(path)).value
            except FocusPathError:
                if path in (PATH_POWER, PATH_INPUT):
                    raise
                # Not every speaker has Dirac Live.
                dirac = path in (PATH_DIRAC_PROFILE, PATH_DIRAC_ENABLED)
                _LOGGER.log(
                    logging.DEBUG if dirac else logging.WARNING,
                    "The speaker has no value at %s",
                    path,
                )
                self._missing.add(path)

        now = monotonic()
        if (
            self._settings_read_at is None
            or now - self._settings_read_at >= SETTINGS_INTERVAL_SECONDS
        ):
            for container in (PATH_SETTINGS, PATH_SETTINGS_MASTER):
                for node in await self.client.get_rows(container):
                    if node.type == "value" and node.path not in self.live_paths:
                        fresh[node.path] = node.value
            if PATH_DIRAC_PROFILE not in self._missing:
                try:
                    rows = await self.client.get_rows(PATH_DIRAC_PROFILES)
                except FocusApiError:
                    # Nothing saved
                    rows = []
                fresh[PATH_DIRAC_PROFILES] = profile_names(rows)
            self._settings_read_at = now

        if PATH_PLAY_TIME not in self._missing:
            playing = fresh.get(PATH_INPUT) == INPUT_STREAMING and (
                player_state(fresh.get(PATH_PLAYER)) in ("playing", "paused")
            )
            try:
                fresh[PATH_PLAY_TIME] = (
                    (await self.client.get_node(PATH_PLAY_TIME)).value
                    if playing
                    else None
                )
                self.play_time_updated_at = dt_util.utcnow()
            except FocusPathError:
                self._missing.add(PATH_PLAY_TIME)
        return fresh

    @callback
    def _track(self) -> None:
        self.tracker.update(wisa_in_use=self.wisa_in_use, wisa_state=self.wisa_state)

    # Events

    async def async_listen(self) -> None:
        """Follow the speaker's event queue until cancelled."""
        delay = EVENT_RETRY_SECONDS
        while True:
            paths = [p for p in self.live_paths if p not in self._missing]
            try:
                queue_id = await self.client.create_queue(paths)
                self._queue = (queue_id, paths)
                self.events_connected = True
                self._events_missed = 0
                # Catch what changed while nobody was listening.
                await self.async_request_refresh()
                while True:
                    events = await self.client.poll_queue(queue_id)
                    delay = EVENT_RETRY_SECONDS
                    if events:
                        self._handle_events(events)
            except FocusError as err:
                _LOGGER.debug("Event queue not available: %s", err)
                self._queue = None
                if self.events_connected:
                    self.events_connected = False
                    # Is the speaker gone, or only the queue?
                    await self.async_request_refresh()
            await asyncio.sleep(delay)
            delay = min(delay * 2, EVENT_RETRY_MAX_SECONDS)

    async def async_stop_listening(self) -> None:
        """Close the event queue on the speaker."""
        if self._queue:
            await self.client.close_queue(*self._queue)
            self._queue = None

    @callback
    def _handle_events(self, events: list[dict[str, Any]]) -> None:
        changed = False
        for event in events:
            path = event.get("path")
            if path not in self.live_paths or "itemValue" not in event:
                continue
            self.events_by_path[path] += 1
            self._apply(path, unwrap(event["itemValue"]))
            # After every single one: a batch can hold a loss and a recovery.
            self._track()
            changed = True
        if changed and self.last_update_success:
            self.async_update_listeners()

    @callback
    def _apply(self, path: str, value: Any) -> None:
        self._changed_at[path] = monotonic()
        self.data = {**(self.data or {}), path: value}

    # Commands

    async def _command(self, coro: Any) -> None:
        try:
            await coro
        except FocusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err

    async def async_set(self, path: str, value: bool | int) -> None:
        """Write a value and show it right away."""
        if isinstance(value, bool):
            await self._command(self.client.set_bool(path, value))
        else:
            await self._command(self.client.set_int(path, value))
        self._apply(path, value)
        self._track()
        self.async_update_listeners()
        # Read the settings back, so that a refused change does not stay visible.
        self._settings_read_at = None
        await self.async_request_refresh()

    async def async_activate(self, path: str, value: Any = True) -> None:
        """Trigger an action."""
        await self._command(self.client.activate(path, value))
        await self.async_request_refresh()


def profile_names(rows: list[Node]) -> dict[int, str]:
    """Return a different name for every Dirac slot."""
    slots = {
        row.value: (row.title or "").strip()
        for row in rows
        if isinstance(row.value, int) and row.value >= 0
    }
    count = Counter(slots.values())
    return {
        slot: name
        if name and count[name] == 1
        else f"{name or 'Profile'} (slot {slot})"
        for slot, name in slots.items()
    }


def player_data(value: Any) -> dict[str, Any]:
    """Return the part of the player data that describes the playback."""
    if not isinstance(value, dict):
        return {}
    logic = value.get("playLogicData")
    return logic if isinstance(logic, dict) else value


def player_state(value: Any) -> str | None:
    """Return playing, paused, stopped or similar."""
    state = player_data(value).get("state")
    return state if isinstance(state, str) else None
