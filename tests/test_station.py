import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zlib

from client.protocol import eid, unit_id
from station.store import DAY, ZONE, initialize, database, Error
from station.service import execute
from station.journal import publish_anchor
from station.intake import BLOCK, ZERO

NOW = 1800000100
SEEDS = [hashlib.sha256(bytes([i])).digest() for i in range(9)]
PASSWORD = "Test account only 123"


def sample(i, j=None, kind=1, when=NOW, topic=0, aux=0, at=None):
    t = when or NOW
    return BLOCK.pack(
        eid(SEEDS[i], t),
        eid(SEEDS[j], at or t) if j is not None else ZERO,
        when,
        -38 if j is not None else 0,
        kind,
        topic,
        aux,
    )


def batch(i, data, gen=1, city=""):
    return dict(
        city=city,
        batch=dict(
            unit=unit_id(SEEDS[i]),
            generation=gen,
            count=len(data) // 20,
            crc=zlib.crc32(data),
            data=base64.b64encode(data).decode(),
        ),
    )


class TestStation(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = initialize(Path(self.tmp.name) / "local.sqlite")
        self.now = NOW
        self.tokens = {}
        self.tags = {}

    def run_as(self, i, command="home", **kw):
        return execute(self.path, command, kw, self.tokens[i], clock=lambda: self.now)[0]

    def add(self, i, nearby=True, touch=True, bind=True):
        _, self.tokens[i] = execute(
            self.path,
            "register",
            dict(account=f"acct{i}", nickname=f"名字{i}", password=PASSWORD),
            clock=lambda: self.now,
        )
        who = self.run_as(
            i, "profile", nearby=nearby, touch=touch, operator="罗盘", city="杭州", game_uid="78901"
        )
        self.tags[i] = who["tag"]
        if bind:
            self.bind(i)

    def bind(self, i):
        return self.run_as(
            i, "device.bind", model="AK50", seed=SEEDS[i].hex(), operator="罗盘", label=f"海风{i}"
        )

    def up(self, i, *items, gen=1, city=""):
        return self.run_as(i, "upload", **batch(i, b"".join(items), gen, city))

    def person(self, i, j, action, **kw):
        return self.run_as(i, "contact", tag=self.tags[j], action=action, **kw)

    def test_account_and_revocation(self):
        self.add(1)
        first = self.tokens[1]
        self.run_as(1, "account.add", account="Other", password=PASSWORD, new_password="Different 123")
        self.assertEqual(self.run_as(1)["accounts"], ["acct1", "other"])
        _, second = execute(
            self.path, "login", dict(account="other", password="Different 123"), clock=lambda: self.now
        )
        self.assertEqual(
            execute(self.path, "home", {}, second, lambda: self.now)[0]["me"]["tag"], self.tags[1]
        )
        self.run_as(1, "account.password", password=PASSWORD, new_password="Changed 123")
        with self.assertRaises(Error):
            execute(self.path, "home", {}, second, lambda: self.now)
        self.run_as(1, "account.remove", account="other", password="Changed 123")
        with self.assertRaises(Error):
            self.run_as(1, "account.erase", confirm="DELETE", password="Changed 123")
        self.run_as(1, "device.release", unit=unit_id(SEEDS[1]), confirm="DROP")
        self.run_as(1, "account.erase", confirm="DELETE", password="Changed 123")
        with self.assertRaises(Error):
            execute(self.path, "home", {}, first, lambda: self.now)

    def test_two_sided_confirmation_and_privacy(self):
        self.add(1)
        self.add(2)
        r = self.up(1, sample(1, 2, 2), city="上海")
        self.assertEqual(r["sha256"], hashlib.sha256(sample(1, 2, 2)).hexdigest())
        self.assertEqual(self.run_as(1)["stats"]["friends"], 0)
        passive = self.run_as(2)["timeline"]["items"][0]
        self.assertEqual(passive["peer"]["tag"], self.tags[1])
        self.assertFalse(passive["own"])
        self.assertNotIn("city", passive)
        self.assertNotIn("rssi", passive)
        self.assertEqual(passive["stamp"] % 900, 0)
        self.up(2, sample(2, 1, 2, NOW - 1))
        for i in (1, 2):
            state = self.run_as(i)
            self.assertEqual(state["stats"]["friends"], 1)
            self.assertEqual(state["stats"]["mutual"], 1)
            self.assertNotIn("game_uid", state["network"]["friends"][0])
            self.assertTrue(state["notifications"])
            self.assertNotIn(SEEDS[i].hex(), json.dumps(state))
            self.run_as(i, "mark", through=state["notifications"][0]["id"])
            self.assertFalse(self.run_as(i)["notifications"])
        self.run_as(2, "profile", share_game=True)
        self.assertEqual(self.run_as(1)["network"]["friends"][0]["game_uid"], "78901")
        self.run_as(2, "profile", nearby=False, touch=False)
        self.assertEqual(self.run_as(1)["stats"]["passive"], 0)
        self.assertIsNone(self.run_as(1)["timeline"]["items"][0]["peer"])

    def test_missing_clock_disagreement_and_optout(self):
        self.add(1)
        self.add(2)
        self.up(1, sample(1, 2, 2, 0))
        self.assertIsNone(self.run_as(1)["timeline"]["items"][0]["peer"])
        self.up(2, sample(2, 1, 2, 0))
        self.assertEqual(self.run_as(1)["stats"]["friends"], 0)
        item = self.run_as(1)["timeline"]["items"][0]
        self.assertIsNone(item["stamp"])
        self.assertTrue(item["mutual"])
        self.assertEqual(item["peer"]["tag"], self.tags[2])
        self.run_as(2, "profile", touch=False)
        self.now += DAY
        self.up(1, sample(1, 2, 2, self.now), gen=2)
        self.up(2, sample(2, 1, 2, self.now - 3), gen=2)
        self.assertEqual(self.run_as(1)["stats"]["friends"], 0)

    def test_late_registration_and_batch_growth(self):
        self.add(1)
        data = sample(1, 2)
        self.up(1, data, city="厦门")
        self.assertIsNone(self.run_as(1)["timeline"]["items"][0]["peer"])
        self.add(2)
        self.assertEqual(self.run_as(2)["stats"]["passive"], 1)
        self.assertEqual(self.run_as(1)["timeline"]["items"][0]["peer"]["tag"], self.tags[2])
        self.now += 12
        upgraded = sample(1, 2, 2, self.now) + sample(1, None, 5, self.now)
        self.up(1, upgraded)
        self.assertEqual(self.run_as(1)["stats"]["scans"], 1)
        self.assertEqual(self.run_as(1)["stats"]["archived"], 2)
        self.assertEqual(self.run_as(1)["stats"]["marks"], 1)
        self.assertEqual(
            self.run_as(1, "export", unit=unit_id(SEEDS[1]), generation=1), batch(1, upgraded)["batch"]
        )
        self.assertEqual(len(self.run_as(1, "batches")["items"]), 1)
        # A repeated older receipt never drops a newer append.
        self.up(1, data)
        with self.assertRaises(Error):
            self.up(1, sample(1, 3), sample(1, None, 5))
        with self.assertRaises(Error):
            self.run_as(2, "export", unit=unit_id(SEEDS[1]), generation=1)
        with self.assertRaises(Error):
            self.run_as(2, "device.bind", seed=SEEDS[1].hex(), model="AK50", operator="重复")
        with self.assertRaises(Error):
            self.run_as(2, "upload", **batch(1, data))

    def test_atomicity_retries_and_corruption(self):
        self.add(1)
        data = sample(1, 2)
        incorrect = batch(1, data)
        incorrect["batch"]["crc"] ^= 1
        with self.assertRaises(Error):
            self.run_as(1, "upload", **incorrect)
        with self.assertRaises(Error):
            self.up(1, data, sample(1, None, 9))
        self.assertEqual(self.run_as(1)["stats"]["archived"], 0)
        with ThreadPoolExecutor(max_workers=6) as pool:
            items = list(pool.map(lambda _: self.up(1, data, city="苏州"), range(12)))
        self.assertTrue(all(item == items[0] for item in items))
        self.assertEqual(self.run_as(1)["stats"]["archived"], 1)
        self.assertEqual(self.run_as(1)["stats"]["places"], 1)

    def test_matching_filter_greetings_pins_and_block(self):
        self.add(1)
        self.add(2)
        self.add(3)
        with self.assertRaises(Error):
            self.person(1, 2, "ask")
        self.run_as(1, "profile", matchable=True)
        self.assertEqual(self.run_as(1, "find")["people"], [])
        self.assertEqual(self.run_as(1)["stats"]["places"], 0)
        self.run_as(2, "profile", matchable=True, operator="帆")
        self.run_as(3, "profile", matchable=True, city="重庆")
        self.assertEqual(self.run_as(1, "find", filter="city")["people"][0]["tag"], self.tags[2])
        self.assertEqual(self.run_as(1, "find", filter="operator")["people"][0]["tag"], self.tags[3])
        self.assertEqual(self.run_as(1, "find", filter="both")["people"], [])
        self.person(1, 2, "ask")
        self.assertEqual(len(self.run_as(2)["network"]["received"]), 1)
        self.person(2, 1, "accept")
        self.assertFalse(self.run_as(1, "find", filter="city")["people"])
        self.person(1, 2, "star", on=True)
        self.assertTrue(self.run_as(1)["network"]["friends"][0]["star"])
        self.assertFalse(self.person(1, 2, "greet")["mutual"])
        self.assertFalse(self.person(1, 2, "greet")["new"])
        self.assertTrue(self.person(2, 1, "greet")["mutual"])
        self.assertEqual(self.run_as(1)["stats"]["resonance"], 1)
        self.now = ((self.now + ZONE) // DAY + 1) * DAY - ZONE
        self.assertFalse(self.run_as(1)["network"]["friends"][0]["got"])
        self.assertTrue(self.person(1, 2, "greet")["new"])
        self.person(1, 2, "block")
        self.assertEqual(self.run_as(2)["network"]["friends"], [])
        self.assertFalse(self.run_as(2, "find")["people"])
        with self.assertRaises(Error):
            self.person(2, 1, "ask")
        self.person(1, 2, "unblock")
        self.assertTrue(self.run_as(1, "find", filter="city")["people"])

    def test_lighthouse_registration_and_city_award(self):
        self.add(1)
        self.add(2)
        self.add(3)
        with database(self.path, lambda: self.now) as db, db.transaction():
            publish_anchor(db, unit_id(SEEDS[2]), 314, "山海展", "宁波", "A 馆 6 号桌")
        self.up(1, sample(1, 3, 4, NOW, 58, 1))
        self.assertEqual(self.run_as(1)["visits"], [])
        self.up(1, sample(1, 2, 4, NOW, 58, 1), gen=2)
        state = self.run_as(1)
        self.assertEqual(state["visits"][0]["number"], 314)
        self.assertEqual(state["footprints"][0]["city"], "宁波")
        self.assertEqual(state["stats"]["visits"], 1)
        self.assertTrue(next(x for x in state["awards"] if x["code"] == "visits-1")["earned"])
        self.assertEqual(self.run_as(2)["stats"]["passive"], 0)

    def test_four_hour_window_pagination_private_notes(self):
        self.add(1)
        self.add(2)
        self.up(1, sample(1, 2))
        first = self.run_as(1)["timeline"]["items"][0]
        self.run_as(1, "note", id=first["id"], note="一楼见到，喜欢画画", favorite=True)
        self.assertFalse(self.run_as(2)["timeline"]["items"][0]["note"])
        self.assertEqual(len(self.run_as(1, "history", scope="favorite")["items"]), 1)
        for gen, dt in enumerate([1800, 14399, 14400], 2):
            self.now = NOW + dt
            self.up(1, sample(1, 2, 1, self.now), gen=gen)
        self.assertEqual(self.run_as(1)["stats"]["scans"], 2)
        self.assertEqual(self.run_as(1)["stats"]["archived"], 4)
        result = self.run_as(1, "history", limit=1)
        self.assertEqual(len(result["items"]), 1)
        next_page = self.run_as(1, "history", limit=1, before=result["before"])
        self.assertEqual(next_page["items"][0]["id"], first["id"])
        self.assertIsNone(next_page["before"])

    def test_journal_date_filter_honours_passive_rounding(self):
        self.add(1)
        self.add(2)
        self.up(1, sample(1, 2))
        rounded = NOW // 900 * 900
        self.assertNotEqual(rounded, NOW)

        def hits(i, t):
            return self.run_as(i, "history", start=t, end=t + 1)["items"]

        self.assertEqual(len(hits(1, NOW)), 1)
        self.assertEqual(len(hits(2, NOW)), 0)
        self.assertEqual(hits(2, rounded)[0]["stamp"], rounded)
        self.assertEqual(len(hits(1, rounded)), 0)
        with self.assertRaises(Error):
            self.run_as(1, "history", start=NOW, end=NOW)

    def test_full_capacity(self):
        self.add(1, nearby=False, touch=False)
        data = b"".join(
            BLOCK.pack(eid(SEEDS[1], NOW), i.to_bytes(6, "little"), NOW, -63, 1, 0, 0)
            for i in range(1, 1537)
        )
        self.assertEqual(self.up(1, data)["count"], 1536)
        state = self.run_as(1)
        self.assertEqual(state["stats"]["today"], 1536)
        self.assertEqual(sum(bool(a["earned"]) for a in state["awards"] if a["metric"] == "scans"), 3)
        self.assertTrue(next(a for a in state["awards"] if a["metric"] == "peak")["earned"])


if __name__ == "__main__":
    unittest.main()
