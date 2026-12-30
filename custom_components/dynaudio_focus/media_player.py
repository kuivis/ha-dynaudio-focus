"""Media player for the speaker pair."""

from datetime import datetime
from typing import Any, override

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityDescription,
    MediaPlayerEntityFeature as Feature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    DOMAIN,
    INPUT_STREAMING,
    INPUTS,
    PATH_INPUT,
    PATH_MUTE,
    PATH_PLAY_TIME,
    PATH_PLAYER,
    PATH_PLAYER_CONTROL,
    PATH_POWER_ON,
    PATH_STANDBY,
    PATH_VOLUME,
)
from .coordinator import FocusConfigEntry, player_data, player_state
from .entity import FocusEntity

PARALLEL_UPDATES = 1

_BASE = (
    Feature.TURN_ON
    | Feature.TURN_OFF
    | Feature.SELECT_SOURCE
    | Feature.VOLUME_SET
    | Feature.VOLUME_STEP
    | Feature.VOLUME_MUTE
)
_CONTROLS = {
    "play": Feature.PLAY,
    "pause": Feature.PAUSE,
    "stop": Feature.STOP,
    "next_": Feature.NEXT_TRACK,
    "previous": Feature.PREVIOUS_TRACK,
}
_STATES = {
    "playing": MediaPlayerState.PLAYING,
    "paused": MediaPlayerState.PAUSED,
    "stopped": MediaPlayerState.IDLE,
    "buffering": MediaPlayerState.BUFFERING,
    "transitioning": MediaPlayerState.BUFFERING,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FocusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the media player."""
    async_add_entities(
        [
            FocusMediaPlayer(
                entry.runtime_data, MediaPlayerEntityDescription(key="player")
            )
        ]
    )


class FocusMediaPlayer(FocusEntity, MediaPlayerEntity):
    """The speaker pair."""

    _attr_name = None
    _attr_device_class = MediaPlayerDeviceClass.SPEAKER
    _attr_media_content_type = MediaType.MUSIC
    _attr_source_list = list(INPUTS.values())
    _attr_volume_step = 0.02

    @property
    def _streaming(self) -> bool:
        return (
            self.coordinator.is_on
            and self.coordinator.value(PATH_INPUT) == INPUT_STREAMING
        )

    @property
    def _player(self) -> dict[str, Any]:
        """Playback details; they only mean something on the streaming input."""
        if not self._streaming:
            return {}
        return player_data(self.coordinator.value(PATH_PLAYER))

    def _details(self, *keys: str) -> dict[str, Any]:
        data: Any = self._player
        for key in keys:
            data = data.get(key) if isinstance(data, dict) else None
        return data if isinstance(data, dict) else {}

    @property
    @override
    def state(self) -> MediaPlayerState:
        """Return the state."""
        if not self.coordinator.is_on:
            return MediaPlayerState.OFF
        if not self._streaming:
            return MediaPlayerState.ON
        state = player_state(self.coordinator.value(PATH_PLAYER))
        return _STATES.get(state or "stopped", MediaPlayerState.ON)

    @property
    @override
    def supported_features(self) -> Feature:
        """Return what can be done right now."""
        features = _BASE
        for control, feature in _CONTROLS.items():
            if self._details("controls").get(control):
                features |= feature
        return features

    @property
    @override
    def source(self) -> str | None:
        """Return the input."""
        return INPUTS.get(self.coordinator.value(PATH_INPUT))

    @property
    @override
    def volume_level(self) -> float | None:
        """Return the volume."""
        volume = self.coordinator.value(PATH_VOLUME)
        return volume / 100 if isinstance(volume, int) else None

    @property
    @override
    def is_volume_muted(self) -> bool | None:
        """Return whether the speakers are muted."""
        return self.coordinator.value(PATH_MUTE)

    @property
    @override
    def media_title(self) -> str | None:
        """Return the title."""
        return self._details("trackRoles").get("title")

    @property
    @override
    def media_artist(self) -> str | None:
        """Return the artist."""
        return self._details("trackRoles", "mediaData", "metaData").get("artist")

    @property
    @override
    def media_album_name(self) -> str | None:
        """Return the album."""
        return self._details("trackRoles", "mediaData", "metaData").get("album")

    @property
    @override
    def media_image_url(self) -> str | None:
        """Return the cover, unless it is one of the speaker's own icons."""
        icon = self._details("trackRoles").get("icon")
        if isinstance(icon, str) and icon.startswith(("http://", "https://")):
            return icon
        return None

    @property
    @override
    def media_duration(self) -> int | None:
        """Return the length in seconds."""
        duration = self._details("status").get("duration") or self._details(
            "trackRoles", "mediaData", "activeResource"
        ).get("duration")
        return duration // 1000 if isinstance(duration, int) else None

    @property
    @override
    def media_position(self) -> int | None:
        """Return the position in seconds."""
        position = self.coordinator.value(PATH_PLAY_TIME)
        if not self._streaming or not isinstance(position, int) or position < 0:
            return None
        return position // 1000

    @property
    @override
    def media_position_updated_at(self) -> datetime | None:
        """Return when the position was read."""
        if self.media_position is None:
            return None
        return self.coordinator.play_time_updated_at

    @override
    async def async_turn_on(self) -> None:
        """Turn on."""
        await self.coordinator.async_activate(PATH_POWER_ON)

    @override
    async def async_turn_off(self) -> None:
        """Go to network standby."""
        await self.coordinator.async_activate(PATH_STANDBY)

    @override
    async def async_select_source(self, source: str) -> None:
        """Choose an input, turning the speakers on first if needed."""
        number = next((n for n, name in INPUTS.items() if name == source), None)
        if number is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_source",
                translation_placeholders={"source": source},
            )
        if not self.coordinator.is_on:
            await self.async_turn_on()
        await self.coordinator.async_set(PATH_INPUT, number)

    @override
    async def async_set_volume_level(self, volume: float) -> None:
        """Set the volume."""
        await self.coordinator.async_set(PATH_VOLUME, round(volume * 100))

    @override
    async def async_mute_volume(self, mute: bool) -> None:
        """Mute or unmute."""
        await self.coordinator.async_set(PATH_MUTE, mute)

    async def _control(self, command: str) -> None:
        await self.coordinator.async_activate(PATH_PLAYER_CONTROL, {"control": command})

    @override
    async def async_media_play(self) -> None:
        """Play."""
        await self._control("play")

    @override
    async def async_media_pause(self) -> None:
        """Pause."""
        await self._control("pause")

    @override
    async def async_media_stop(self) -> None:
        """Stop."""
        await self._control("stop")

    @override
    async def async_media_next_track(self) -> None:
        """Skip to the next track."""
        await self._control("next")

    @override
    async def async_media_previous_track(self) -> None:
        """Skip to the previous track."""
        await self._control("previous")
