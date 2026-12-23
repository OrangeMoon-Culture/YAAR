"""The public visual pass code must not function as a profile lookup."""
from concurrent.futures import ThreadPoolExecutor
import json
import unittest
from station.exchange import parse_code, new_code, expiry_minute, ALPHABET, TTL, LIMIT
from station.store import database, Error
from station.service import execute
from tests import test_station as fixtures


class VisualExchange(unittest.TestCase):
    run_as = fixtures.TestStation.run_as
    add = fixtures.TestStation.add
    person = fixtures.TestStation.person

    def setUp(self):
        fixtures.TestStation.setUp(self)
        self.cards = {}
        for i in (1, 2, 3):
            self.add(i, nearby=False, touch=False, bind=False)
            self.cards[i] = self.run_as(i, "exchange.issue")["card"]

    def status(self, i):
        return self.run_as(i, "exchange.status")

    def request(self, i, name, **kw):
        c = self.status(i)["card"]
        return self.run_as(i, "exchange." + name, own=c["code"], revision=c["revision"], **kw)

    def send(self, a, b):
        return self.request(a, "offer", peer=self.cards[b]["code"])

    def invisible(self, a, b):
        with self.assertRaises(Error):
            self.run_as(a, "card", tag=self.tags[b])
        with self.assertRaises(Error):
            self.person(a, b, "ask")

    def test_switched_cookie(self):
        for action in ("status", "issue", "revoke"):
            with self.assertRaises(Error) as error:
                self.run_as(1, "exchange." + action, actor=self.tags[2])
            self.assertEqual(error.exception.status, 409)
        self.assertEqual(self.status(1), self.run_as(1, "exchange.status", actor=self.tags[1]))

    def test_mutual_only(self):
        self.assertEqual(self.run_as(1, "exchange.issue")["card"], self.cards[1])
        self.assertEqual(self.cards[1]["expires"], self.now + TTL)
        self.invisible(1, 2)
        first = self.send(1, 2)
        self.assertIsNone(first["offers"][0]["peer"])
        self.assertEqual(self.status(2)["offers"], [])
        self.assertNotIn(self.tags[2], json.dumps(first))
        self.invisible(1, 2)
        self.invisible(2, 1)
        self.assertEqual(first, self.send(1, 2))
        self.send(3, 1)
        self.send(3, 2)
        pair = self.send(2, 1)["offers"][0]["peer"]
        self.assertEqual(set(pair), {"tag", "nickname", "operator", "color"})
        self.assertEqual(pair["tag"], self.tags[1])
        for a, b in ((1, 2), (2, 1)):
            other = self.run_as(a, "card", tag=self.tags[b])
            self.assertEqual(other["relationship"], "none")
            for key in ("city", "account", "game_uid", "share_game", "unit", "code"):
                self.assertNotIn(key, other)
            self.assertEqual(self.status(a)["offers"][0]["peer"]["tag"], self.tags[b])
        for i in (1, 2):
            self.invisible(3, i)
        self.assertTrue(all(not x["peer"] for x in self.status(3)["offers"]))
        with database(self.path) as db:
            for table in ("contacts", "events", "meetings", "notices", "places", "visits"):
                self.assertEqual(db.value("SELECT count(*) FROM " + table), 0)
        self.person(1, 2, "ask")
        self.person(2, 1, "accept")
        self.assertEqual(self.run_as(1, "card", tag=self.tags[2])["relationship"], "friend")
        self.request(2, "revoke")
        self.assertEqual(self.run_as(1, "card", tag=self.tags[2])["relationship"], "friend")
        self.person(1, 2, "remove")
        self.invisible(1, 2)

    def test_withdraw_and_stale(self):
        self.send(1, 2)
        self.send(2, 1)
        ref = self.status(1)["offers"][0]["ref"]
        with self.assertRaises(Error):
            self.request(3, "withdraw", ref=ref)
        self.request(1, "withdraw", ref=ref)
        self.assertEqual(self.status(1)["offers"], [])
        self.assertFalse(self.status(2)["offers"][0]["peer"])
        self.invisible(1, 2)
        self.invisible(2, 1)
        for rev in (0, 1, True, "2", -1):
            with self.assertRaises(Error):
                self.run_as(
                    1,
                    "exchange.offer",
                    own=self.cards[1]["code"],
                    peer=self.cards[2]["code"],
                    revision=rev,
                )
        self.send(1, 2)
        self.request(1, "revoke")
        self.invisible(2, 1)
        self.assertFalse(self.status(2)["offers"][0]["peer"])
        fresh = self.run_as(1, "exchange.issue")["card"]
        self.assertNotEqual(fresh["code"], self.cards[1]["code"])
        self.send(1, 2)
        self.invisible(1, 2)
        self.cards[1] = fresh
        entries = self.send(2, 1)["offers"]
        self.assertEqual(len(entries), 2)
        self.assertEqual([x["peer"]["tag"] for x in entries if x["peer"]], [self.tags[1]])

    def test_block_does_not_answer_a_scan(self):
        unmatched = self.send(1, 2)
        self.person(2, 1, "block")
        self.assertEqual(unmatched, self.status(1))
        self.send(2, 1)
        self.person(2, 1, "unblock")
        for a, b in ((1, 2), (2, 1)):
            self.invisible(a, b)
            item = self.status(a)["offers"][0]
            self.assertFalse(item["peer"])
            self.request(a, "withdraw", ref=item["ref"])
        self.send(1, 2)
        self.send(2, 1)
        self.person(2, 1, "block")
        self.person(2, 1, "unblock")
        for i in (1, 2):
            self.assertEqual(self.status(i)["offers"], [])
        self.invisible(1, 2)

    def test_reject_remove_withdraw_request(self):
        for action in ("reject", "withdraw", "remove"):
            self.send(1, 2)
            self.send(2, 1)
            self.person(1, 2, "ask")
            if action == "remove":
                self.person(2, 1, "accept")
            self.person(1 if action == "withdraw" else 2, 2 if action == "withdraw" else 1, action)
            self.invisible(1, 2)
            self.invisible(2, 1)
            self.assertFalse(self.status(2)["offers"])

    def test_retirement_and_delete(self):
        self.send(1, 2)
        self.send(2, 1)
        self.send(3, 1)
        self.run_as(1, "account.erase", password=fixtures.PASSWORD, confirm="DELETE")
        with database(self.path) as db:
            self.assertEqual(db.value("SELECT count(*) FROM exchange_cards"), 2)
            self.assertEqual(db.value("SELECT count(*) FROM exchange_offers"), 2)
            self.assertIsNone(db.row("PRAGMA foreign_key_check"))
        self.assertIsNone(self.status(2)["offers"][0]["peer"])
        self.now += TTL
        self.assertIsNone(self.status(2)["card"])
        with database(self.path) as db:
            for table in ("exchange_cards", "exchange_offers"):
                self.assertEqual(db.value("SELECT count(*) FROM " + table), 0)

    def test_earlier_deadline(self):
        self.now += 100
        self.request(1, "revoke")
        self.cards[1] = self.run_as(1, "exchange.issue")["card"]
        self.send(1, 2)
        self.send(2, 1)
        self.now += TTL - 101
        self.assertTrue(self.status(1)["offers"][0]["peer"])
        self.now += 1
        self.assertFalse(self.status(1)["offers"][0]["peer"])
        self.assertIsNone(self.status(2)["card"])
        self.invisible(1, 2)
        with self.assertRaises(Error):
            self.run_as(
                2,
                "exchange.offer",
                own=self.cards[2]["code"],
                peer=self.cards[1]["code"],
                revision=1,
            )

    def test_malformed_and_wrong_station(self):
        code = self.cards[1]["code"]
        self.assertEqual(len(code), 35)
        self.assertEqual(parse_code(code), code)
        self.assertEqual(expiry_minute(code), ((self.now + TTL) // 60) * 60)
        for when in (self.now - 61, self.now + TTL + 61):
            with self.assertRaises(Error):
                self.request(1, "offer", peer=new_code(code[3:7], when))
        alternate = "ABCD" if code[3:7] != "ABCD" else "1234"
        for bad in (
            None,
            True,
            code,
            code.lower(),
            code + "0",
            code[:34],
            {},
            ["a"],
            new_code(alternate, self.now + TTL),
            code[3:],
            *[code[:i] + "O" + code[i + 1 :] for i in range(35)],
        ):
            with self.assertRaises(Error):
                self.request(1, "offer", peer=bad)
        for action in ("issue", "status", "offer", "revoke", "withdraw", "other"):
            with self.assertRaises(Error):
                self.run_as(1, "exchange." + action, typo=1)
        for action in ("issue", "status"):
            with self.assertRaises(Error):
                execute(self.path, "exchange." + action, {})
        with self.assertRaises(Error):
            self.run_as(
                1,
                "exchange.offer",
                own=self.cards[2]["code"],
                peer=self.cards[3]["code"],
                revision=0,
            )
        self.assertFalse(self.status(1)["offers"])
        fake = new_code(code[3:7], self.now + TTL)
        item = self.request(1, "offer", peer=fake)["offers"][0]
        self.assertIsNone(item["peer"])
        self.assertEqual(item["tail"], fake[-5:])
        self.assertNotIn(fake, json.dumps(item))

    def test_simultaneous_and_limit(self):
        def attempt(i):
            try:
                self.run_as(
                    1,
                    "exchange.offer",
                    own=self.cards[1]["code"],
                    peer=self.cards[i]["code"],
                    revision=0,
                )
                return True
            except Error as e:
                self.assertEqual(e.status, 409)
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(attempt, (2, 3))), 1)
        self.assertEqual(len(self.status(1)["offers"]), 1)
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(
                len(
                    set(
                        pool.map(
                            lambda _: self.run_as(1, "exchange.issue")["card"]["code"], range(2)
                        )
                    )
                ),
                1,
            )
        mark = self.cards[1]["code"][3:7]
        for i in range(1, LIMIT):
            self.run_as(
                1,
                "exchange.offer",
                own=self.cards[1]["code"],
                peer=new_code(mark, self.now + TTL),
                revision=i,
            )
        with self.assertRaises(Error):
            self.request(1, "offer", peer=new_code(mark, self.now + TTL))
        self.assertEqual(len(self.status(1)["offers"]), LIMIT)
        self.assertEqual(len(ALPHABET), 32)


if __name__ == "__main__":
    unittest.main()
