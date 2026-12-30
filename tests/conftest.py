"""A simulated Focus 50, built from the output of the real speaker."""
import asyncio, json
from aiohttp import web
import pytest, pytest_socket

M = "settings:/dynaudio/master/"
S = "settings:/dynaudio/"
WISA = "ui:/settings/deviceSettings/wisaState"

def i32(v): return {"type": "i32_", "i32_": v}
def boo(v): return {"type": "bool_", "bool_": v}
def txt(v): return {"type": "string_", "string_": v}
def power(t): return {"type": "powerTarget", "powerTarget": {"target": t, "nextReason": "none", "reason": "userActivity", "nextTarget": "none"}}

class Speaker:
    def __init__(self):
        self.nodes = {
            "powermanager:target": power("online"),
            M + "inputSource": i32(1), "player:volume": i32(25),
            "settings:/mediaPlayer/mute": boo(False),
            "player:player/data": {"state": "stopped"},
            M + "soundBalance": i32(1), M + "wisaRate": i32(1), M + "wisaDelay": i32(685),
            M + "audioTransmission": i32(1),
            S + "nightMode": boo(False), S + "dynamicBassExtension": boo(False),
            S + "wakeUpOptical": boo(False), S + "wakeUpCoax": boo(False), S + "wakeUpLineIn": boo(False),
            S + "fixedWisaVolume": boo(True), S + "stereoBalance": i32(0), S + "maxStartupVolume": i32(23),
            M + "masterMode": i32(1), "settings:/dirac/activeFilter": i32(2), "settings:/dirac/filteringEnabled": boo(True),
            "settings:/deviceName": txt("Focus 50"),
            "settings:/system/primaryMacAddress": txt("AA:BB:CC:00:11:22"),
            "settings:/zz/wifiPassword": txt("hunter2"),
            WISA: i32(2),
        }
        self.profiles = [("NAD target curve", 0), ("Harman 6dB", 1), ("Audio advance 5dB", 4), ("Harman 4dB", 2)]
        self.events_ok = True
        self.down = False
        self.queue = asyncio.Queue()
        self.calls = []
        self.subscribed = []

    def children(self, path):
        base = path.rstrip("/") + "/"
        out, seen = [], set()
        for p in self.nodes:
            if p.startswith(base):
                head, _, rest = p[len(base):].partition("/")
                if rest:
                    if head not in seen:
                        seen.add(head)
                        out.append({"type": "container", "title": head, "path": base + head})
                else:
                    out.append(self.node(p))
        return out

    def node(self, p):
        n = {"type": "value", "title": p.rsplit("/")[-1], "path": p, "value": self.nodes[p], "modifiable": True}
        if p == WISA:
            n["edit"] = {"type": "enum_", "enumPath": "settings:/dynaudio/wisaSourceStateValues"}
        return n

    def push(self, path, value):
        self.nodes[path] = value
        self.queue.put_nowait({"path": path, "itemType": "update", "itemValue": value})

    @staticmethod
    def bad(p):
        return web.json_response({"error": {"actionReply": {}, "message": f"Node at path '{p}' does not exist", "title": "Error", "name": "CMAbstractWorker::invalidPath"}})

    async def handle(self, req):
        if self.down:
            req.transport.close()
            return web.Response()
        q = req.query; p = q.get("path"); what = req.match_info["what"]
        if what == "getData":
            return web.json_response(self.node(p)) if p in self.nodes else self.bad(p)
        if what == "getRows":
            rows = self.children(p)
            if p == "dirac:/filterSettings": rows = [{"type": "value", "title": t, "value": i32(v)} for t, v in self.profiles]
            return web.json_response({"rowsVersion": 0, "rowsCount": len(rows), "rows": rows}) if rows else self.bad(p)
        if what == "setData":
            v = json.loads(q["value"]); self.calls.append((q["roles"], p, v))
            if q["roles"] == "activate":
                if p == "ui:/poweronline": self.push("powermanager:target", power("online"))
                if p == "ui:/powernetworkstandby": self.push("powermanager:target", power("networkStandby"))
                return web.Response(text="")
            if p not in self.nodes: return self.bad(p)
            if v["type"] == "i32_" and p in ("player:volume", M + "inputSource"): v = i32(int(v["i32_"]))
            self.push(p, v)
            return web.json_response(True)
        if what == "event/modifyQueue":
            if not self.events_ok: return web.Response(status=404, text="nope")
            b = await req.json()
            if b['unsubscribe']:
                self.subscribed = []; return web.json_response(b['queueId'])
            self.subscribed = [s["path"] for s in (await req.json())["subscribe"]]
            return web.json_response("{q1}")
        if what == "event/pollQueue":
            try: ev = await asyncio.wait_for(self.queue.get(), 0.5)
            except TimeoutError: return web.json_response([])
            out = [ev]
            while not self.queue.empty(): out.append(self.queue.get_nowait())
            return web.json_response(out)
        return web.Response(status=404)

@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations):
    pytest_socket.enable_socket()
    pytest_socket.socket_allow_hosts(["127.0.0.1", "localhost"])

@pytest.fixture
async def speaker(hass, monkeypatch):
    sp = Speaker()
    app = web.Application(); app.router.add_route("*", "/api/{what:.*}", sp.handle)
    runner = web.AppRunner(app, shutdown_timeout=0.1); await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0); await site.start()
    sp.host = "127.0.0.1:%d" % site._server.sockets[0].getsockname()[1]
    yield sp
    for e in hass.config_entries.async_loaded_entries('dynaudio_focus'):
        await hass.config_entries.async_unload(e.entry_id)
    await asyncio.sleep(.6)
    await runner.cleanup()
