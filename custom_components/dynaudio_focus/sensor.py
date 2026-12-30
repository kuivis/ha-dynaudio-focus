"""Sensors."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfFrequency, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .const import (
    MASTER_MODES,
    PATH_MASTER_MODE,
    PATH_POWER,
    PATH_SETTINGS,
    PATH_SETTINGS_MASTER,
    WISA_STATES,
)
from .coordinator import FocusConfigEntry, FocusCoordinator
from .dropouts import DropoutTracker
from .entity import FocusEntity


@dataclass(frozen=True, kw_only=True)
class FocusSensorDescription(SensorEntityDescription):
    """A value read from the speaker."""

    value_fn: Callable[[FocusCoordinator], Any]


@dataclass(frozen=True, kw_only=True)
class FocusDropoutSensorDescription(SensorEntityDescription):
    """A value derived from the stored dropouts."""

    value_fn: Callable[[DropoutTracker], Any]


def _power_reason(coordinator: FocusCoordinator) -> str | None:
    power = coordinator.value(PATH_POWER)
    return power.get("reason") if isinstance(power, dict) else None


WISA_LINK = FocusSensorDescription(
    key="wisa_link",
    translation_key="wisa_link",
    device_class=SensorDeviceClass.ENUM,
    options=list(WISA_STATES.values()),
    value_fn=lambda c: WISA_STATES.get(c.wisa_state),
)

SENSORS = (
    FocusSensorDescription(
        key="master_mode",
        translation_key="master_mode",
        device_class=SensorDeviceClass.ENUM,
        options=list(MASTER_MODES.values()),
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: MASTER_MODES.get(c.value(PATH_MASTER_MODE)),
    ),
    FocusSensorDescription(
        key="wisa_rate",
        translation_key="wisa_rate",
        device_class=SensorDeviceClass.FREQUENCY,
        native_unit_of_measurement=UnitOfFrequency.KILOHERTZ,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: {0: 48, 1: 96}.get(
            c.value(f"{PATH_SETTINGS_MASTER}/wisaRate")
        ),
    ),
    FocusSensorDescription(
        key="speaker_link",
        translation_key="speaker_link",
        device_class=SensorDeviceClass.ENUM,
        options=["wisa", "spdif"],
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: {0: "wisa", 1: "spdif"}.get(
            c.value(f"{PATH_SETTINGS_MASTER}/audioTransmission")
        ),
    ),
    FocusSensorDescription(
        key="wisa_delay",
        translation_key="wisa_delay",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda c: c.value(f"{PATH_SETTINGS_MASTER}/wisaDelay"),
    ),
    FocusSensorDescription(
        key="power_reason",
        translation_key="power_reason",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_power_reason,
    ),
    FocusSensorDescription(
        key="wisa_volume",
        translation_key="wisa_volume",
        device_class=SensorDeviceClass.ENUM,
        options=["fixed", "variable"],
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: {True: "fixed", False: "variable"}.get(
            c.value(f"{PATH_SETTINGS}/fixedWisaVolume")
        ),
    ),
)

DROPOUT_SENSORS = (
    FocusDropoutSensorDescription(
        key="dropouts_today",
        translation_key="dropouts_today",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda t: t.today,
    ),
    FocusDropoutSensorDescription(
        key="last_dropout",
        translation_key="last_dropout",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda t: dt_util.parse_datetime(t.last["start"]) if t.last else None,
    ),
    FocusDropoutSensorDescription(
        key="last_dropout_duration",
        translation_key="last_dropout_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        value_fn=lambda t: t.last["duration"] if t.last else None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FocusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    coordinator = entry.runtime_data
    # The link state only exists once its path is known.
    descriptions = (WISA_LINK, *SENSORS) if coordinator.wisa_path else SENSORS
    async_add_entities(FocusSensor(coordinator, d) for d in descriptions)
    async_add_entities(FocusDropoutSensor(coordinator, d) for d in DROPOUT_SENSORS)


class FocusSensor(FocusEntity, SensorEntity):
    """A value read from the speaker."""

    entity_description: FocusSensorDescription

    @property
    @override
    def native_value(self) -> Any:
        """Return the value."""
        return self.entity_description.value_fn(self.coordinator)


class FocusDropoutSensor(FocusEntity, SensorEntity):
    """A value derived from the stored dropouts."""

    entity_description: FocusDropoutSensorDescription

    @property
    @override
    def available(self) -> bool:
        """The dropouts are stored in Home Assistant."""
        return True

    @property
    @override
    def native_value(self) -> Any:
        """Return the value."""
        return self.entity_description.value_fn(self.coordinator.tracker)

    @override
    async def async_added_to_hass(self) -> None:
        """Update after a dropout and at midnight."""
        await super().async_added_to_hass()

        @callback
        def update(*_: Any) -> None:
            self.async_write_ha_state()

        @callback
        def midnight(_now: datetime) -> None:
            self.async_write_ha_state()

        self.async_on_remove(self.coordinator.tracker.async_add_listener(update))
        self.async_on_remove(
            async_track_time_change(self.hass, midnight, hour=0, minute=0, second=0)
        )
