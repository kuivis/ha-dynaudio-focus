import asyncio
from datetime import timedelta
import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from custom_components.dynaudio_focus import coordinator as co
from custom_components.dynaudio_focus.dropouts import DropoutTracker
from .conftest import WISA, M, S, i32, boo, power

D = "dynaudio_focus"; MP = "media_player.focus_50"

async def until(cond, t=5):
    async with asyncio.timeout(t):
        while not cond(): await asyncio.sleep(0.02)

async def setup(hass, sp, **options):
    e = MockConfigEntry(domain=D, title="Focus 50", unique_id="aa:bb:cc:00:11:22",
        data={"host": sp.host, "mac": "aa:bb:cc:00:11:22"}, options=options)
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    if sp.events_ok:
        await until(lambda: e.runtime_data.events_connected)
        await asyncio.sleep(1.3)
    return e

def st(hass, e): return hass.states.get(e).state
async def call(hass, d, s, resp=False, **data):
    return await hass.services.async_call(d, s, data, blocking=True, return_response=resp)

async def test_flow(hass, speaker):
    r = await hass.config_entries.flow.async_init(D, context={"source": "user"})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"host": "127.0.0.1:1"})
    assert r["errors"] == {"base": "cannot_connect"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"host": speaker.host})
    assert r["type"] == "create_entry" and r["title"] == "Focus 50"
    e = r["result"]; assert e.unique_id == "aa:bb:cc:00:11:22"
    # reconfigure
    r = await hass.config_entries.flow.async_init(D, context={"source": "reconfigure", "entry_id": e.entry_id})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"host": speaker.host})
    assert r["reason"] == "reconfigure_successful"
    # options validate the path
    r = await hass.config_entries.options.async_init(e.entry_id)
    for bad, err in (("x:/y", "no_such_path"), ("player:volume", "not_a_wisa_state")):
        r = await hass.config_entries.options.async_configure(r["flow_id"], {"wisa_state_path": bad})
        assert r["errors"] == {"wisa_state_path": err}
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"wisa_state_path": WISA})
    assert r["type"] == "create_entry"
    await hass.async_block_till_done()
    assert st(hass, "sensor.focus_50_wisa_link") == "connected"

async def test_not_dynaudio(hass, speaker):
    del speaker.nodes[M + "inputSource"]
    r = await hass.config_entries.flow.async_init(D, context={"source": "user"})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"host": speaker.host})
    assert r["errors"] == {"base": "not_dynaudio"}

async def test_no_identity(hass, speaker):
    del speaker.nodes["settings:/system/primaryMacAddress"]
    r = await hass.config_entries.flow.async_init(D, context={"source": "user"})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"host": speaker.host})
    assert r["type"] == "create_entry"
    await hass.async_block_till_done()
    assert st(hass, MP) == "on"

async def test_state_and_control(hass, speaker):
    e = await setup(hass, speaker)
    s = hass.states.get(MP)
    assert s.state == "on" and s.attributes["source"] == "WiSA" and s.attributes["volume_level"] == .25
    assert hass.states.get("sensor.focus_50_wisa_link") is None
    assert st(hass, "sensor.focus_50_wisa_sample_rate") == "96"
    assert st(hass, "sensor.focus_50_speaker_to_speaker_audio") == "spdif"
    assert st(hass, "sensor.focus_50_volume_on_wisa_input") == "fixed"
    assert st(hass, "sensor.focus_50_power_state_reason") == "userActivity"
    assert st(hass, "sensor.focus_50_dropouts_today") == "0"
    speaker.push("player:volume", i32(40))
    await until(lambda: hass.states.get(MP).attributes["volume_level"] == .4)
    await call(hass, "media_player", "volume_set", entity_id=MP, volume_level=.3)
    assert speaker.calls[-1] == ("value", "player:volume", {"type": "i32_", "i32_": "30"})
    assert hass.states.get(MP).attributes["volume_level"] == .3
    await call(hass, "media_player", "volume_mute", entity_id=MP, is_volume_muted=True)
    assert speaker.calls[-1] == ("value", "settings:/mediaPlayer/mute", {"type": "bool_", "bool_": True})
    await call(hass, "media_player", "turn_off", entity_id=MP)
    await until(lambda: st(hass, MP) == "off")
    speaker.calls.clear()
    await call(hass, "media_player", "select_source", entity_id=MP, source="WiSA")
    assert [c[1] for c in speaker.calls] == ["ui:/poweronline", M + "inputSource"]
    assert speaker.calls[0] == ("activate", "ui:/poweronline", True)
    assert speaker.calls[1][2] == {"type": "i32_", "i32_": "1"}
    await until(lambda: st(hass, MP) == "on")
    await call(hass, "switch", "turn_on", entity_id="switch.focus_50_night_mode")
    assert speaker.nodes[S + "nightMode"] == boo(True)
    await call(hass, "select", "select_option", entity_id="select.focus_50_sound_balance", option="dark")
    assert speaker.nodes[M + "soundBalance"] == i32(2)
    assert await hass.config_entries.async_unload(e.entry_id)
    assert speaker.subscribed == []

async def test_streaming(hass, speaker):
    speaker.nodes[M + "inputSource"] = i32(0)
    speaker.nodes["player:player/data/playTime"] = {"type": "i64_", "i64_": 61000}
    speaker.nodes["player:player/data"] = {"state": "playing", "controls": {"pause": True, "next_": True},
        "status": {"duration": 200000}, "trackRoles": {"title": "T", "icon": "http://x/y.jpg",
        "mediaData": {"metaData": {"artist": "A", "album": "B"}}}}
    await setup(hass, speaker)
    a = hass.states.get(MP)
    assert a.state == "playing" and a.attributes["media_title"] == "T" and a.attributes["media_artist"] == "A"
    assert a.attributes["media_duration"] == 200 and a.attributes["media_position"] == 61
    await call(hass, "media_player", "media_pause", entity_id=MP)
    assert speaker.calls[-1] == ("activate", "player:player/control", {"control": "pause"})

async def test_wisa_dropout_by_event(hass, speaker):
    e = await setup(hass, speaker, wisa_state_path=WISA)
    speaker.push(WISA, i32(1))
    await until(lambda: st(hass, "sensor.focus_50_wisa_link") == "not_connected")
    assert st(hass, "sensor.focus_50_dropouts_today") == "0"
    await asyncio.sleep(.3)
    speaker.push(WISA, i32(2))
    await until(lambda: st(hass, "sensor.focus_50_dropouts_today") == "1")
    ev = hass.states.get("event.focus_50_dropout")
    assert ev.attributes["event_type"] == "wisa_link" and ev.attributes["duration"] >= .3
    # the button within a minute is the same dropout
    await call(hass, "button", "press", entity_id="button.focus_50_mark_dropout")
    await hass.async_block_till_done()
    assert st(hass, "sensor.focus_50_dropouts_today") == "1"
    assert hass.states.get("event.focus_50_dropout").attributes["signals"] == ["wisa_link", "manual"]
    # switching off is not a dropout
    speaker.push(WISA, i32(1)); speaker.push("powermanager:target", power("networkStandby"))
    await until(lambda: st(hass, MP) == "off")
    speaker.push("powermanager:target", power("online")); speaker.push(WISA, i32(2))
    await until(lambda: st(hass, "sensor.focus_50_wisa_link") == "connected")
    assert st(hass, "sensor.focus_50_dropouts_today") == "1"
    # loss and recovery in one batch are both seen
    speaker.push(WISA, i32(1)); speaker.push(WISA, i32(2))
    await until(lambda: st(hass, "sensor.focus_50_dropouts_today") == "2")
    # survives a reload
    assert await hass.config_entries.async_reload(e.entry_id)
    assert st(hass, "sensor.focus_50_dropouts_today") == "2"

async def test_wisa_dropout_by_polling(hass, speaker, monkeypatch):
    speaker.events_ok = False
    monkeypatch.setattr(co, "INTERVAL_FAST", timedelta(seconds=.2))
    await setup(hass, speaker, wisa_state_path=WISA)
    speaker.nodes[WISA] = i32(1)
    await until(lambda: st(hass, "sensor.focus_50_wisa_link") == "not_connected", 8)
    speaker.nodes[WISA] = i32(2)
    await until(lambda: st(hass, "sensor.focus_50_dropouts_today") == "1", 8)

async def test_network_loss(hass, speaker, monkeypatch):
    monkeypatch.setattr(co, "INTERVAL_OFFLINE", timedelta(seconds=.3))
    await setup(hass, speaker)
    speaker.down = True
    await until(lambda: st(hass, MP) == "unavailable", 15)
    assert st(hass, "binary_sensor.focus_50_primary_on_network") == "off"
    assert st(hass, "sensor.focus_50_dropouts_today") == "0"
    speaker.down = False
    await until(lambda: st(hass, MP) == "on", 15)
    assert st(hass, "sensor.focus_50_dropouts_today") == "1"
    assert hass.states.get("event.focus_50_dropout").attributes["event_type"] == "network"

async def test_silent_event_queue(hass, speaker):
    """The queue opens, but never delivers anything."""
    e = await setup(hass, speaker)
    c = e.runtime_data
    for v in (31, 32):
        speaker.nodes["player:volume"] = i32(v)
        await c.async_refresh()
    assert not c.events_work and c.update_interval == co.INTERVAL_WATCH
    speaker.push(M + "masterMode", i32(0))
    await until(lambda: c.events_work)
    await c.async_refresh()
    assert c.update_interval == co.INTERVAL_EVENTS

async def test_actions(hass, speaker):
    await setup(hass, speaker)
    r = await call(hass, D, "find_wisa_state", True)
    assert [m["path"] for m in r["matches"]] == [WISA] and r["matches"][0]["value"] == 2 and r["complete"]
    assert M + "wisaRate" in [m["path"] for m in r["related"]]
    r = await call(hass, D, "read_path", True, path=M + "soundBalance")
    assert r["node"]["value"] == 1
    r = await call(hass, D, "read_path", True, path="settings:/dynaudio")
    assert len(r["rows"]) > 5
    r = await call(hass, D, "read_path", True, path="settings:/zz")
    assert "hunter2" not in str(r)
    with pytest.raises(HomeAssistantError): await call(hass, D, "read_path", True, path="settings:/network")
    assert speaker.calls == []

async def test_refused_write(hass, speaker):
    await setup(hass, speaker)
    del speaker.nodes[S + "nightMode"]
    with pytest.raises(HomeAssistantError):
        await call(hass, "switch", "turn_on", entity_id="switch.focus_50_night_mode")

async def test_long_loss_ignored(hass, freezer):
    t = DropoutTracker(hass, "x")
    t.update(wisa_in_use=True, wisa_state=2); t.update(wisa_in_use=True, wisa_state=1)
    freezer.tick(301); t.update(wisa_in_use=True, wisa_state=2)
    assert t.today == 0
    for _ in range(2):
        t.update(wisa_in_use=True, wisa_state=1); freezer.tick(10); t.update(wisa_in_use=True, wisa_state=2); freezer.tick(20)
    assert t.today == 2 and t.last["duration"] == 10
    freezer.tick(86400 * 2); assert t.today == 0

async def test_diagnostics(hass, speaker):
    from custom_components.dynaudio_focus.diagnostics import async_get_config_entry_diagnostics as diag
    e = await setup(hass, speaker)
    d = str(await diag(hass, e)); assert "127.0.0.1" not in d and "AA:BB" not in d

DP = "select.focus_50_dirac_profile"

async def test_dirac(hass, speaker):
    e = await setup(hass, speaker)
    s = hass.states.get(DP)
    assert s.state == "Harman 4dB"
    assert s.attributes["options"] == ["NAD target curve", "Harman 6dB", "Audio advance 5dB", "Harman 4dB"]
    await call(hass, "select", "select_option", entity_id=DP, option="Audio advance 5dB")
    assert speaker.calls[-1] == ("value", "settings:/dirac/activeFilter", {"type": "i32_", "i32_": "4"})
    assert st(hass, DP) == "Audio advance 5dB"
    speaker.push("settings:/dirac/activeFilter", i32(1))  # changed in the Dynaudio app
    await until(lambda: st(hass, DP) == "Harman 6dB")
    await call(hass, "switch", "turn_off", entity_id="switch.focus_50_dirac_live")
    assert speaker.nodes["settings:/dirac/filteringEnabled"] == boo(False)
    c = e.runtime_data
    speaker.profiles = [("A", 0), ("A", 1), ("", 3)]
    c._settings_read_at = None; await c.async_refresh()
    assert hass.states.get(DP).attributes["options"] == ["A (slot 0)", "A (slot 1)", "Profile (slot 3)"]
    speaker.push("settings:/dirac/activeFilter", i32(-1))
    await until(lambda: st(hass, DP) == "unknown")
    speaker.profiles = []
    c._settings_read_at = None; await c.async_refresh()
    assert st(hass, DP) == "unavailable"

async def test_without_dirac_and_master_mode(hass, speaker, caplog):
    for p in ("settings:/dirac/activeFilter", "settings:/dirac/filteringEnabled", M + "masterMode"): del speaker.nodes[p]
    e = await setup(hass, speaker)
    assert hass.states.get(DP) is None and hass.states.get("switch.focus_50_dirac_live") is None
    assert st(hass, MP) == "on" and e.runtime_data.update_interval == co.INTERVAL_EVENTS
    assert "settings:/dirac/activeFilter" not in speaker.subscribed

async def test_master_mode(hass, speaker):
    await setup(hass, speaker)
    assert st(hass, "sensor.focus_50_master_mode") == "slave"
    speaker.push(M + "masterMode", i32(0))
    await until(lambda: st(hass, "sensor.focus_50_master_mode") == "master")
    assert st(hass, "sensor.focus_50_dropouts_today") == "0"
