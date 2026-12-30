"""The Dynaudio Focus integration."""

from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import FocusClient
from .const import DOMAIN
from .coordinator import FocusConfigEntry, FocusCoordinator
from .dropouts import DropoutTracker
from .services import async_setup_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.EVENT,
    Platform.MEDIA_PLAYER,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FocusConfigEntry) -> bool:
    """Set up a speaker."""
    client = FocusClient(entry.data[CONF_HOST], async_get_clientsession(hass))
    tracker = DropoutTracker(hass, entry.entry_id)
    await tracker.async_load()
    coordinator = FocusCoordinator(hass, entry, client, tracker)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_create_background_task(
        hass, coordinator.async_listen(), f"{DOMAIN} events"
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FocusConfigEntry) -> bool:
    """Unload a speaker."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_stop_listening()
        await entry.runtime_data.tracker.async_save()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: FocusConfigEntry) -> None:
    """Delete the stored dropouts with the speaker."""
    await DropoutTracker(hass, entry.entry_id).async_remove()
