"""Read-only actions for exploring the speaker."""

from collections import deque
import re
from typing import Any

import voluptuous as vol

from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, service

from .api import FocusApiError, FocusClient, FocusError, Node
from .const import DOMAIN, WISA_STATE_ENUM

_SCAN_ROOTS = (
    "ui:/settings",
    "ui:/deviceControl",
    "settings:/dynaudio",
    "settings:/ui",
)
_SCAN_DEPTH = 5
_SCAN_LIMIT = 150
# Never read these: they can hold account and network details.
_PRIVATE = re.compile(
    r"network|wi-?fi|wlan|ssid|passw|psk|token|secret|credential|account|user"
    r"|services|airable|spotify|tidal|qobuz|deezer|napster|amazon|google|cast|bluetooth",
    re.IGNORECASE,
)

_ENTRY = {vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string}


def _describe(node: Node) -> dict[str, Any]:
    result = {"path": node.path, "type": node.type, "title": node.title}
    if node.type == "value":
        private = _PRIVATE.search(node.path) or _PRIVATE.search(node.title or "")
        result["value"] = "**hidden**" if private else node.value
        result["values_at"] = node.edit.get("enumPath")
    return {key: value for key, value in result.items() if value is not None}


def _client(call: ServiceCall) -> FocusClient:
    entry = service.async_get_config_entry(
        call.hass, DOMAIN, call.data.get(ATTR_CONFIG_ENTRY_ID)
    )
    return entry.runtime_data.client


async def _read(call: ServiceCall) -> ServiceResponse:
    """Read one path and what is directly under it."""
    client, path = _client(call), call.data["path"].strip()
    if _PRIVATE.search(path):
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="private_path"
        )
    result: dict[str, Any] = {}
    try:
        try:
            result["node"] = _describe(await client.get_node(path))
        except FocusApiError as err:
            result["node_error"] = str(err)
        try:
            result["rows"] = [_describe(node) for node in await client.get_rows(path)]
        except FocusApiError as err:
            result["rows_error"] = str(err)
    except FocusError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="command_failed",
            translation_placeholders={"error": str(err)},
        ) from err
    return result


async def _find_wisa_state(call: ServiceCall) -> ServiceResponse:
    """Walk the speaker's menus and settings and list everything about WiSA."""
    client = _client(call)
    matches: list[dict[str, Any]] = []
    related: list[dict[str, Any]] = []
    todo = deque((root, 1) for root in _SCAN_ROOTS)
    seen = set(_SCAN_ROOTS)
    reads = 0
    while todo and reads < _SCAN_LIMIT:
        path, depth = todo.popleft()
        reads += 1
        try:
            rows = await client.get_rows(path)
        except FocusApiError:
            continue
        except FocusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        for node in rows:
            if not node.path or node.path in seen or _PRIVATE.search(node.path):
                continue
            seen.add(node.path)
            if node.edit.get("enumPath") == WISA_STATE_ENUM:
                matches.append(_describe(node))
            elif "wisa" in f"{node.path} {node.title}".lower():
                related.append(_describe(node))
            if node.type == "container" and depth < _SCAN_DEPTH:
                todo.append((node.path, depth + 1))
    return {
        "matches": matches,
        "related": related,
        "menus_read": reads,
        "complete": not todo,
    }


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions, for administrators only."""
    service.async_register_admin_service(
        hass,
        DOMAIN,
        "read_path",
        _read,
        vol.Schema({**_ENTRY, vol.Required("path"): cv.string}),
        SupportsResponse.ONLY,
    )
    service.async_register_admin_service(
        hass,
        DOMAIN,
        "find_wisa_state",
        _find_wisa_state,
        vol.Schema(_ENTRY),
        SupportsResponse.ONLY,
    )
