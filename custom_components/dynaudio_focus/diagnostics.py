"""Diagnostics download, for support."""

from typing import Any

from homeassistant.core import HomeAssistant

from .const import PATH_PLAYER
from .coordinator import FocusConfigEntry, player_state


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: FocusConfigEntry
) -> dict[str, Any]:
    """Return settings and dropouts, without the address or what is playing."""
    coordinator = entry.runtime_data
    values = dict(coordinator.data)
    values[PATH_PLAYER] = {"state": player_state(values.get(PATH_PLAYER))}
    return {
        "reachable": coordinator.last_update_success,
        "events_connected": coordinator.events_connected,
        "events_received": coordinator.events_received,
        "events_by_path": dict(coordinator.events_by_path),
        "wisa_state_path": coordinator.wisa_path,
        "values": values,
        "dropouts": coordinator.tracker.dropouts,
    }
