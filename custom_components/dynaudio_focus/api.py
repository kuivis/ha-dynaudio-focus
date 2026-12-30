"""Minimal client for the local StreamSDK HTTP API of the Focus speakers.

Writes use GET requests to ``setData``, in exactly the form the Dynaudio app
uses. Only ``modifyQueue`` is a POST.
"""

import asyncio
import contextlib
from dataclasses import dataclass, field
import json
from typing import Any

import aiohttp

from .const import PATH_INPUT, PATH_VOLUME

REQUEST_TIMEOUT = 8.0
_NUMBERS_AS_TEXT = (PATH_INPUT, PATH_VOLUME)


class FocusError(Exception):
    """Base error."""


class FocusConnectionError(FocusError):
    """The speaker did not answer, or not with something usable."""


class FocusApiError(FocusError):
    """The speaker answered with an error."""


class FocusPathError(FocusApiError):
    """The path does not exist on this speaker."""


def unwrap(value: Any) -> Any:
    """Turn {"type": "i32_", "i32_": 1} into 1; leave other values alone."""
    if isinstance(value, dict):
        kind = value.get("type")
        if isinstance(kind, str) and kind in value:
            return value[kind]
    return value


@dataclass(slots=True)
class Node:
    """One node of the speaker's tree."""

    path: str
    type: str | None = None
    title: str | None = None
    value: Any = None
    modifiable: bool = False
    edit: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_api(cls, data: dict[str, Any], path: str = "") -> Node:
        """Create a node from a getData or getRows answer."""
        edit = data.get("edit")
        return cls(
            path=data.get("path") or path,
            type=data.get("type"),
            title=data.get("title"),
            value=unwrap(data.get("value")),
            modifiable=bool(data.get("modifiable")),
            edit=edit if isinstance(edit, dict) else {},
        )


class FocusClient:
    """Talk to one speaker."""

    def __init__(self, host: str, session: aiohttp.ClientSession) -> None:
        """Initialize the client."""
        self.host = host
        self._session = session
        netloc = f"[{host}]" if host.count(":") > 1 else host
        self._base = f"http://{netloc}/api"
        # The speaker is a small device: never send it two requests at once.
        # The long poll for events is the exception, it has to stay open.
        self._lock = asyncio.Lock()

    async def _request(
        self,
        method: str,
        endpoint: str,
        *,
        params: dict[str, str] | None = None,
        payload: dict[str, Any] | None = None,
        timeout: float = REQUEST_TIMEOUT,
    ) -> Any:
        try:
            async with self._session.request(
                method,
                f"{self._base}/{endpoint}",
                params=params,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as response:
                status = response.status
                text = await response.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise FocusConnectionError(f"No answer from {self.host}: {err!r}") from err
        try:
            data = json.loads(text) if text.strip() else None
        except ValueError as err:
            raise FocusConnectionError(
                f"Unreadable answer from {self.host} (HTTP {status})"
            ) from err
        if isinstance(data, dict) and isinstance(data.get("error"), dict):
            error = data["error"]
            message = str(error.get("message") or error.get("name") or "unknown error")
            if str(error.get("name", "")).endswith("invalidPath"):
                raise FocusPathError(message)
            raise FocusApiError(message)
        if status >= 400:
            raise FocusConnectionError(f"HTTP {status} from {self.host}")
        return data

    async def get_node(self, path: str) -> Node:
        """Read one node."""
        async with self._lock:
            data = await self._request(
                "GET", "getData", params={"path": path, "roles": "@all"}
            )
        if isinstance(data, list):
            data = data[0] if data else None
        if not isinstance(data, dict):
            raise FocusApiError(f"Unexpected answer for {path}")
        return Node.from_api(data, path)

    async def get_rows(self, path: str, limit: int = 100) -> list[Node]:
        """List what is under a container."""
        async with self._lock:
            data = await self._request(
                "GET",
                "getRows",
                params={"path": path, "roles": "@all", "from": "0", "to": str(limit)},
            )
        rows = data.get("rows") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            raise FocusApiError(f"Unexpected answer for {path}")
        return [Node.from_api(row) for row in rows if isinstance(row, dict)]

    async def _set(self, path: str, role: str, value: Any) -> None:
        async with self._lock:
            await self._request(
                "GET",
                "setData",
                params={
                    "path": path,
                    "roles": role,
                    "value": json.dumps(value, separators=(",", ":")),
                },
            )

    async def set_int(self, path: str, value: int) -> None:
        """Write a whole number.

        The Dynaudio app sends the input and the volume as text, and the speaker
        converts them. Other settings, such as the Dirac profile, are stored
        exactly as sent and stop working when they hold text.
        """
        number = str(value) if path in _NUMBERS_AS_TEXT else value
        await self._set(path, "value", {"type": "i32_", "i32_": number})

    async def set_bool(self, path: str, value: bool) -> None:
        """Write a true/false value."""
        await self._set(path, "value", {"type": "bool_", "bool_": value})

    async def activate(self, path: str, value: Any = True) -> None:
        """Trigger an action."""
        await self._set(path, "activate", value)

    async def create_queue(self, paths: list[str]) -> str:
        """Subscribe to value changes and return the queue ID."""
        async with self._lock:
            data = await self._request(
                "POST",
                "event/modifyQueue",
                payload={
                    "queueId": "",
                    "subscribe": [{"path": p, "type": "itemWithValue"} for p in paths],
                    "unsubscribe": [],
                },
            )
        if not isinstance(data, str) or not data:
            raise FocusApiError("The speaker did not return an event queue")
        return data

    async def poll_queue(self, queue_id: str, wait: int = 10) -> list[dict[str, Any]]:
        """Wait for changes."""
        data = await self._request(
            "GET",
            "event/pollQueue",
            params={"queueId": queue_id, "timeout": str(wait)},
            timeout=wait + REQUEST_TIMEOUT,
        )
        if not isinstance(data, list):
            raise FocusApiError("Unexpected answer from the event queue")
        return [event for event in data if isinstance(event, dict)]

    async def close_queue(self, queue_id: str, paths: list[str]) -> None:
        """Unsubscribe; if this fails, the speaker cleans up by itself."""
        with contextlib.suppress(FocusError):
            await self._request(
                "POST",
                "event/modifyQueue",
                payload={
                    "queueId": queue_id,
                    "subscribe": [],
                    "unsubscribe": [
                        {"path": p, "type": "itemWithValue"} for p in paths
                    ],
                },
                timeout=2,
            )
