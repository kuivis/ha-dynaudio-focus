"""Base entity."""

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import FocusCoordinator


class FocusEntity(CoordinatorEntity[FocusCoordinator]):
    """An entity of the speaker pair."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: FocusCoordinator, description: EntityDescription
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        entry = coordinator.config_entry
        base = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{base}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, base)},
            connections=(
                {(CONNECTION_NETWORK_MAC, entry.data["mac"])}
                if entry.data.get("mac")
                else set()
            ),
            manufacturer="Dynaudio",
            model="Focus",
            name=entry.title,
            configuration_url=f"http://{coordinator.client.host}",
        )


class FocusPathEntity(FocusEntity):
    """An entity that shows one value of the speaker."""

    path: str

    @property
    def available(self) -> bool:
        """Only available when the speaker has the value."""
        return super().available and self.coordinator.value(self.path) is not None
