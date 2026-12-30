"""Config flow for Dynaudio Focus."""

from typing import Any, override

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac

from .api import FocusApiError, FocusClient, FocusError
from .const import (
    CONF_WISA_STATE_PATH,
    DOMAIN,
    PATH_INPUT,
    PATH_MAC,
    PATH_NAME,
    PATH_SERIAL,
    WISA_STATES,
)

HOST_SCHEMA = vol.Schema({vol.Required(CONF_HOST): str})


class FocusConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a speaker by its address."""

    VERSION = 1

    async def _text(self, client: FocusClient, path: str) -> str | None:
        try:
            value = (await client.get_node(path)).value
        except FocusError:
            return None
        return value if isinstance(value, str) and value else None

    async def _identify(self, host: str) -> tuple[str | None, dict[str, Any]]:
        """Return an error key, or the title, ID and data of the speaker."""
        client = FocusClient(host, async_get_clientsession(self.hass))
        try:
            await client.get_node(PATH_INPUT)
        except FocusApiError:
            return "not_dynaudio", {}
        except FocusError, ValueError:
            return "cannot_connect", {}
        mac = await self._text(client, PATH_MAC)
        mac = format_mac(mac) if mac else None
        return None, {
            "title": await self._text(client, PATH_NAME) or "Dynaudio Focus",
            "id": mac or await self._text(client, PATH_SERIAL),
            "data": {CONF_HOST: host, "mac": mac},
        }

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the address."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            self._async_abort_entries_match({CONF_HOST: host})
            error, found = await self._identify(host)
            if error:
                errors["base"] = error
            else:
                if found["id"]:
                    await self.async_set_unique_id(found["id"])
                    self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                return self.async_create_entry(title=found["title"], data=found["data"])
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(HOST_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            error, found = await self._identify(user_input[CONF_HOST].strip())
            if error:
                errors["base"] = error
            elif entry.unique_id and found["id"] != entry.unique_id:
                errors["base"] = "other_speaker"
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates=found["data"]
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                HOST_SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: ConfigEntry) -> FocusOptionsFlow:
        """Return the options flow."""
        return FocusOptionsFlow()


class FocusOptionsFlow(OptionsFlowWithReload):
    """Set where the WiSA link state is read."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the path, and check it before saving."""
        errors: dict[str, str] = {}
        if user_input is not None:
            path = user_input.get(CONF_WISA_STATE_PATH, "").strip()
            if path:
                client = FocusClient(
                    self.config_entry.data[CONF_HOST],
                    async_get_clientsession(self.hass),
                )
                try:
                    value = (await client.get_node(path)).value
                except FocusApiError:
                    errors[CONF_WISA_STATE_PATH] = "no_such_path"
                except FocusError:
                    errors["base"] = "cannot_connect"
                else:
                    if isinstance(value, bool) or value not in WISA_STATES:
                        errors[CONF_WISA_STATE_PATH] = "not_a_wisa_state"
            if not errors:
                return self.async_create_entry(
                    data={CONF_WISA_STATE_PATH: path} if path else {}
                )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Optional(CONF_WISA_STATE_PATH): str}),
                user_input or self.config_entry.options,
            ),
            errors=errors,
        )
