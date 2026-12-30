"""Sound balance and Dirac Live profile."""

from typing import override

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PATH_DIRAC_PROFILE, PATH_SETTINGS_MASTER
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
    """Add the selects."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            FocusSoundBalance(
                coordinator,
                SelectEntityDescription(
                    key="sound_balance",
                    translation_key="sound_balance",
                    entity_category=EntityCategory.CONFIG,
                    options=OPTIONS,
                ),
            )
        ]
    )
    if coordinator.value(PATH_DIRAC_PROFILE) is not None:
        async_add_entities(
            [
                FocusDiracProfile(
                    coordinator,
                    SelectEntityDescription(
                        key="dirac_profile",
                        translation_key="dirac_profile",
                        entity_category=EntityCategory.CONFIG,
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


class FocusDiracProfile(FocusPathEntity, SelectEntity):
    """The saved Dirac Live profiles, by the names given in Dirac Live."""

    path = PATH_DIRAC_PROFILE

    @property
    @override
    def available(self) -> bool:
        """Only available when a profile is saved."""
        return super().available and bool(self.coordinator.dirac_profiles)

    @property
    @override
    def options(self) -> list[str]:
        """Return the names."""
        return list(self.coordinator.dirac_profiles.values())

    @property
    @override
    def current_option(self) -> str | None:
        """Return the selected profile."""
        return self.coordinator.dirac_profiles.get(self.coordinator.value(self.path))

    @override
    async def async_select_option(self, option: str) -> None:
        """Change the profile."""
        for slot, name in self.coordinator.dirac_profiles.items():
            if name == option:
                await self.coordinator.async_set(self.path, slot)
                return
