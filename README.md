# Dynaudio Focus for Home Assistant

Unofficial Home Assistant integration for Dynaudio Focus active speakers (newer models: 10, 30 and 50), controlled through the Primary's local HTTP API. Not affiliated with Dynaudio.

**Status: early version.** It was built from a Focus 50's API output and has so far only been tested against a simulated speaker, on Home Assistant 2026.12.4. The Focus 10 and 30 are untested.

## What you get
- **Media player:** power, input, volume, mute, and play/pause/skip for the built-in streamer
- **Settings:** night mode, dynamic bass extension, sound balance. Off by default: wake on optical/coaxial/line, stereo balance, maximum startup volume
- **Status:** Primary on network, WiSA sample rate, speaker-to-speaker audio, power state reason, volume on WiSA input
- **Dropouts:** an event, dropouts today, last dropout and its duration, and a Mark dropout button
- **WiSA link:** appears once the path of the live state is set under the integration's options

## How dropouts are counted
- WiSA link lost and back within 5 minutes, while the speakers are on with the WiSA input. Needs the path of the live state
- The Primary gone from the network and back within 5 minutes, in the same situation
- The Mark dropout button
- Different signals within a minute of each other count as one dropout

Turning the speakers off or changing the input is never counted.

## Install
Needs Home Assistant 2026.12 or newer.

1. In Home Assistant, go to Settings > Marketplace > Add from link and enter `kuivis/ha-dynaudio-focus`.
2. Open it in the Marketplace and install it. Restart Home Assistant if it asks you to.
3. Settings > Devices & services > Add integration > Dynaudio Focus, and enter the Primary's IP address.
4. Developer tools > Actions > "Find the WiSA link state". Paste any path listed under `matches` into the integration's options.

New versions show up under Settings > Updates.

## Remove
Delete the integration under Settings > Devices & services, then remove it in the Marketplace and restart.

## Not offered on purpose
Master mode, left/right, passthrough, audio transmission, WiSA rate and WiSA delay. A wrong value could break the pairing or the sound.

The speaker's API has no login. Never open it to the internet.
