"""Constants for the Dynaudio Focus integration."""

from datetime import timedelta

DOMAIN = "dynaudio_focus"

CONF_WISA_STATE_PATH = "wisa_state_path"

# Actions. These two are the ones the Dynaudio app itself uses.
PATH_POWER_ON = "ui:/poweronline"
PATH_STANDBY = "ui:/powernetworkstandby"
PATH_PLAYER_CONTROL = "player:player/control"

# Live values
PATH_POWER = "powermanager:target"
PATH_INPUT = "settings:/dynaudio/master/inputSource"
PATH_VOLUME = "player:volume"
PATH_MUTE = "settings:/mediaPlayer/mute"
PATH_PLAYER = "player:player/data"
PATH_PLAY_TIME = "player:player/data/playTime"

# Containers that hold the settings
PATH_SETTINGS = "settings:/dynaudio"
PATH_SETTINGS_MASTER = "settings:/dynaudio/master"

# Identity
PATH_NAME = "settings:/deviceName"
PATH_MAC = "settings:/system/primaryMacAddress"
PATH_SERIAL = "settings:/system/serialNumber"

WISA_STATE_ENUM = "settings:/dynaudio/wisaSourceStateValues"
WISA_CONNECTED = 2
WISA_STATES = {0: "not_paired", 1: "not_connected", 2: "connected"}

INPUT_STREAMING = 0
INPUT_WISA = 1
# The speaker calls input 0 "S810", its streaming module.
INPUTS = {0: "Streaming", 1: "WiSA", 2: "Optical", 3: "Coaxial", 4: "Line in"}

# How often to read the speaker. Changes normally arrive as events, so with a
# working event queue the poll is only a safety net.
INTERVAL_EVENTS = timedelta(seconds=30)
INTERVAL_POLLING = timedelta(seconds=10)
INTERVAL_FAST = timedelta(seconds=2)
INTERVAL_OFFLINE = timedelta(seconds=5)
SETTINGS_INTERVAL_SECONDS = 60

# A link or network loss longer than this is not counted as a dropout: the hub
# or the speaker was most likely switched off.
MAX_DROPOUT = timedelta(minutes=5)
# Different signals this close together describe the same dropout.
MERGE_WINDOW = timedelta(seconds=60)
