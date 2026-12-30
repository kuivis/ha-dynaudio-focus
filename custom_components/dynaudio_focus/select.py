"""Sound balance."""

from typing import override

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PATH_SETTINGS_MASTER
from .coordinator import FocusConfigEntry
from .entity import FocusPathEntity

PARALLEL_UPDATES = 1

# In the order of the speaker's own numbers.
OPTIONS = ["bright", "neutral", "dark"]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FocusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the select."""
    async_add_entities(
        [
            FocusSoundBalance(
                entry.runtime_data,
                SelectEntityDescription(
                    key="sound_balance",
                    translation_key="sound_balance",
                    entity_category=EntityCategory.CONFIG,
                    options=OPTIONS,
                ),
            )
        ]
    )


class FocusSoundBalance(FocusPathEntity, SelectEntity):
    """Bright, neutral or dark."""

    path = f"{PATH_SETTINGS_MASTER}/soundBalance"

    @property
    @override
    def current_option(self) -> str | None:
        """Return the setting."""
        value = self.coordinator.value(self.path)
        return OPTIONS[value] if value in range(len(OPTIONS)) else None

    @override
    async def async_select_option(self, option: str) -> None:
        """Change the setting."""
        await self.coordinator.async_set(self.path, OPTIONS.index(option))
