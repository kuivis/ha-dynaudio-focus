"""Volume limits and balance."""

from dataclasses import dataclass
from typing import override

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PATH_SETTINGS
from .coordinator import FocusConfigEntry
from .entity import FocusPathEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class FocusNumberDescription(NumberEntityDescription):
    """A numeric setting."""

    path: str
    factor: int = 1


NUMBERS = (
    FocusNumberDescription(
        key="stereo_balance",
        translation_key="stereo_balance",
        path=f"{PATH_SETTINGS}/stereoBalance",
        factor=10,
        native_min_value=-3,
        native_max_value=3,
        native_step=0.1,
        native_unit_of_measurement="dB",
        mode=NumberMode.SLIDER,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
    FocusNumberDescription(
        key="max_startup_volume",
        translation_key="max_startup_volume",
        path=f"{PATH_SETTINGS}/maxStartupVolume",
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FocusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the numbers."""
    async_add_entities(FocusNumber(entry.runtime_data, d) for d in NUMBERS)


class FocusNumber(FocusPathEntity, NumberEntity):
    """A numeric setting."""

    entity_description: FocusNumberDescription

    @property
    def path(self) -> str:
        """Return where the setting lives."""
        return self.entity_description.path

    @property
    @override
    def native_value(self) -> float | None:
        """Return the setting."""
        value = self.coordinator.value(self.path)
        if not isinstance(value, int):
            return None
        factor = self.entity_description.factor
        return value if factor == 1 else value / factor

    @override
    async def async_set_native_value(self, value: float) -> None:
        """Change the setting."""
        await self.coordinator.async_set(
            self.path, round(value * self.entity_description.factor)
        )
