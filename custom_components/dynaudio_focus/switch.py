"""Switches."""

from typing import Any, override

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PATH_SETTINGS
from .coordinator import FocusConfigEntry, FocusCoordinator
from .entity import FocusPathEntity

PARALLEL_UPDATES = 1

# key, setting, enabled by default
SWITCHES = (
    ("night_mode", "nightMode", True),
    ("bass_extension", "dynamicBassExtension", True),
    ("wake_optical", "wakeUpOptical", False),
    ("wake_coaxial", "wakeUpCoax", False),
    ("wake_line_in", "wakeUpLineIn", False),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FocusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the switches."""
    async_add_entities(
        FocusSwitch(
            entry.runtime_data,
            SwitchEntityDescription(
                key=key,
                translation_key=key,
                entity_category=EntityCategory.CONFIG,
                entity_registry_enabled_default=enabled,
            ),
            f"{PATH_SETTINGS}/{setting}",
        )
        for key, setting, enabled in SWITCHES
    )


class FocusSwitch(FocusPathEntity, SwitchEntity):
    """A true/false setting."""

    def __init__(
        self,
        coordinator: FocusCoordinator,
        description: SwitchEntityDescription,
        path: str,
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, description)
        self.path = path

    @property
    @override
    def is_on(self) -> bool | None:
        """Return the setting."""
        return self.coordinator.value(self.path)

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the setting on."""
        await self.coordinator.async_set(self.path, True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the setting off."""
        await self.coordinator.async_set(self.path, False)
