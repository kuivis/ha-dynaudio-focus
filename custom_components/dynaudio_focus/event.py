"""Event entity that fires on every dropout."""

from typing import Any, override

from homeassistant.components.event import EventEntity, EventEntityDescription
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import FocusConfigEntry
from .dropouts import CAUSES
from .entity import FocusEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FocusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the event entity."""
    async_add_entities(
        [
            FocusDropoutEvent(
                entry.runtime_data,
                EventEntityDescription(
                    key="dropout", translation_key="dropout", event_types=CAUSES
                ),
            )
        ]
    )


class FocusDropoutEvent(FocusEntity, EventEntity):
    """Fires after a dropout, with its start and length."""

    @property
    @override
    def available(self) -> bool:
        """Stay available, so that a network loss does not hide the event."""
        return True

    @override
    async def async_added_to_hass(self) -> None:
        """Follow the tracker."""
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.tracker.async_add_listener(self._dropout))

    @callback
    def _dropout(self, cause: str, dropout: dict[str, Any]) -> None:
        self._trigger_event(
            cause,
            {
                "started": dropout["start"],
                "ended": dropout["end"],
                "duration": dropout["duration"],
                "signals": list(dropout["causes"]),
            },
        )
        self.async_write_ha_state()
