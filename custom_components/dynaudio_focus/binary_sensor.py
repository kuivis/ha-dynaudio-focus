"""Whether the Primary answers on the network."""

from typing import override

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import FocusConfigEntry
from .entity import FocusEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FocusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensor."""
    async_add_entities(
        [
            FocusReachable(
                entry.runtime_data,
                BinarySensorEntityDescription(
                    key="network",
                    translation_key="network",
                    device_class=BinarySensorDeviceClass.CONNECTIVITY,
                    entity_category=EntityCategory.DIAGNOSTIC,
                ),
            )
        ]
    )


class FocusReachable(FocusEntity, BinarySensorEntity):
    """On while the speaker answers."""

    @property
    @override
    def available(self) -> bool:
        """Stay available, because being offline is the point."""
        return True

    @property
    @override
    def is_on(self) -> bool:
        """Return whether the last read worked."""
        return self.coordinator.last_update_success
