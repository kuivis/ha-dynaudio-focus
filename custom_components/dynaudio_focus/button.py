"""Button for marking a dropout by ear."""

from typing import override

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import FocusConfigEntry
from .entity import FocusEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FocusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the button."""
    async_add_entities(
        [
            FocusMarkDropout(
                entry.runtime_data,
                ButtonEntityDescription(
                    key="mark_dropout", translation_key="mark_dropout"
                ),
            )
        ]
    )


class FocusMarkDropout(FocusEntity, ButtonEntity):
    """Record a dropout now."""

    @property
    @override
    def available(self) -> bool:
        """Stay available: the speaker may be offline during a dropout."""
        return True

    @override
    async def async_press(self) -> None:
        """Record it."""
        self.coordinator.tracker.mark()
        # Look at the speaker while the sound is still gone.
        await self.coordinator.async_request_refresh()
