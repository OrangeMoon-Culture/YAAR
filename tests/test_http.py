from http.client import HTTPConnection
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest

from station.httpd import Server
from station.store import initialize


VERSION = Path("firmware/release.txt").read_text("ascii").strip()
IMAGES = Path(".work/images") / VERSION


class Browser:
    def __init__(self, port):
        self.port = port
        self.origin = f"http://127.0.0.1:{port}"
        self.cookie = ""

    def send(self, cmd, data=None, expected=200, **headers):
        client = HTTPConnection("127.0.0.1", self.port, timeout=10)
        request = {
            "Origin": self.origin,
            "Content-Type": "application/json",
            "X-YAAR": "1",
            "Cookie": self.cookie,
        }
        request.update(headers)
        try:
            if data is None:
                client.request("GET", cmd, headers=request)
            else:
                client.request(
                    "POST",
                    "/api/" + cmd,
                    data if isinstance(data, bytes) else json.dumps(data).encode("utf8"),
                    request,
                )
            res = client.getresponse()
            text = res.read()
            if res.status != expected:
                raise AssertionError((cmd, res.status, expected, text[:128]))
            if res.getheader("Set-Cookie"):
                cookie = res.getheader("Set-Cookie")
                assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
                self.cookie = cookie.split(";")[0]
            assert "no-store" in res.getheader("Cache-Control", "")
            assert res.getheader("X-Content-Type-Options") == "nosniff"
            return json.loads(text)
        finally:
            client.close()


class TestHTTP(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = initialize(Path(self.tmp.name) / "http.sqlite")
        self.start()

    def start(self, **args):
        self.server = Server(("127.0.0.1", 0), self.path, **args)
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.03,), daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.c = Browser(self.server.server_port)

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def register(self):
        self.c.send("register", dict(account="test.local", nickname="本机测试", password="Local Only 123!"))
        self.assertTrue(self.c.cookie.startswith("yaar="))

    def test_session_isolation_and_inputs(self):
        self.assertFalse(self.c.send("/api/version")["demo"])
        self.c.send("home", {}, 401)
        self.c.send("home", {}, 403, Origin="https://elsewhere.invalid")
        self.c.send("home", {}, 403, **{"X-YAAR": ""})
        self.c.send("/api/version", None, 403, Host="example.invalid")
        self.c.send("home", {}, 415, **{"Content-Type": "text/plain"})
        self.c.send("home", b"{", 400)
        self.c.send("home", b'"\\udfff"', 400)
        self.c.send("home", b"x" * 100000, 413)
        self.c.send("/../station/schema.sql", None, 404)
        self.c.send("/.work/units/owner.json", None, 404)
        self.register()
        self.assertEqual(self.c.send("home", {})["me"]["nickname"], "本机测试")
        self.c.send("demo", {}, 404)
        self.c.send("demo.peers", {}, 404)
        self.c.send("firmware", {"model": "AK50"}, 404)
        Browser(self.server.server_port).send("home", {}, 401)
        self.c.send("logout", {})
        self.c.send("home", {}, 401)
        with self.assertRaises(ValueError):
            Server(("0.0.0.0", 0), self.path)

    def test_two_demo_views(self):
        self.doCleanups()
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = initialize(Path(self.tmp.name) / "demo.sqlite")
        from station.demo import install

        install(self.path)
        self.start(demo=True)
        self.c.send("demo.peers", {}, 401)
        self.c.send("demo", {})
        one = self.c.send("home", {})
        peers = self.c.send("demo.peers", {})["peers"]
        self.assertEqual([p["model"] for p in peers], ["EF47", "AK50D", "EF47D"])
        self.assertTrue(all(set(row) == {"name", "eid", "model"} and len(row["eid"]) == 12 for row in peers))
        self.assertEqual({b["model"] for b in one["devices"]}, {"AK50", "EF47", "AK50D", "EF47D", "AK50E", "EF47E"})
        self.assertEqual(one["stats"]["visits"], 1)
        self.c.send("demo", {"as": "friend"})
        two = self.c.send("home", {})
        self.assertEqual(two["stats"]["friends"], 1)
        self.assertEqual(one["me"]["tag"], two["network"]["friends"][0]["tag"])
        self.assertEqual(len(two["timeline"]["items"]), 1)

    @unittest.skipUnless(
        (IMAGES / "AK50/manifest.json").exists() and os.name == "nt", "Local build bundle"
    )
    def test_published_images(self):
        self.stop_server()
        self.start(updates=IMAGES)
        self.assertEqual(self.c.send("/api/version")["firmware"], {m:VERSION for m in ("AK50","EF47","AK50D","EF47D","AK50E","EF47E")})
        self.c.send("firmware", {"model": "AK50"}, 401)
        self.register()
        fw = self.c.send("firmware", {"model": "EF47"})
        self.assertGreater(len(fw["image"]), 100000)
        self.assertNotIn("owner", json.dumps(fw))

    @unittest.skipUnless(
        Path(".work/test/session.so").exists() and os.name == "posix", "Linux C host fixture"
    )
    def test_device_to_sqlite(self):
        import asyncio
        from tests.board_fixture import Board
        from client.protocol import Op, MODELS

        self.register()

        async def run():
            b = Board(2)
            s = b.connect()
            await s.login()
            await s.call(Op.BIND)
            state = await s.info()
            owner = s.seed(state)
            self.c.send("device.bind", dict(seed=owner.hex(), model=MODELS[state.model], operator="巡游者"))
            b.close()
            b.hw.fixture_event(3500)
            s = b.connect()
            await s.login()

            async def write(batch):
                return self.c.send("upload", {"batch": batch, "city": "杭州"})

            self.assertEqual(await s.sync(write), 1)
            self.assertEqual((await s.info()).count, 0)
            b.close()
            b.boot()
            self.assertEqual((await b.connect().login()).count, 0)
            snapshot = self.c.send("home", {})
            self.assertEqual(snapshot["stats"]["marks"], 1)
            self.assertEqual(snapshot["stats"]["places"], 0)
            self.assertEqual(snapshot["timeline"]["items"][0]["stamp"], state.epoch + 3)

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
