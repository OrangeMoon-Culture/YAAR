from pathlib import Path
from tempfile import TemporaryDirectory
import base64
import json
import hmac
from client.archive import save_offline
from client.protocol import health_report, agenda_bytes, agenda_report, next_report, Journal, daylight_report
from client.__main__ import appointment
import argparse
from client.ble import Transport
import hashlib
import random
import unittest
from client.protocol import Session, Config, ProtocolError, DeviceError, Op, crc, eid, records, u32
from tests.board_fixture import Board, KEY

NOW = 1_800_000_006


class TestLink(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.b = Board()
        self.s = self.b.connect()

    async def owner(self):
        self.assertFalse((await self.s.login(NOW)).bound)
        await self.s.call(Op.BIND)
        self.assertTrue((await self.s.info()).bound)

    async def rejects(self, op, body, code):
        with self.assertRaises(DeviceError) as ctx:
            await self.s.call(op, body)
        self.assertEqual(ctx.exception.code, code)

    async def test_daylight(self):
        await self.owner()
        await self.rejects(Op.DAYLIGHT, b"", 1)
        with self.assertRaises(ValueError):
            await self.s.daylight(1)
        for model in (5, 6):
            self.b = Board(model)
            self.s = self.b.connect()
            await self.s.login(NOW)
            await self.rejects(Op.DAYLIGHT, b"", 4)
            await self.s.call(Op.BIND)
            for bad in (True, -1, 3, "0", 0.5):
                with self.assertRaises(ValueError):
                    await self.s.daylight(bad)
            for b in (bytes([3]), bytes(2), bytes([255])):
                await self.rejects(Op.DAYLIGHT, b, 3)
            self.assertEqual((await self.s.daylight())["cap"], 255)
            await self.s.call(Op.PANEL, bytes([1]))
            chosen = await self.s.daylight(2)
            self.assertEqual((chosen["mode"], chosen["cap"]), ("cover", 0))
            self.b.hw.fixture_fail(1)
            self.assertEqual(await self.s.daylight(2), chosen)
            await self.rejects(Op.DAYLIGHT, bytes([1]), 6)
            self.b.hw.fixture_fail(0)
            self.assertEqual(await self.s.daylight(), chosen)
            self.b.close()
            self.b.boot()
            self.s = self.b.connect()
            state = await self.s.login(NOW)
            self.assertTrue(state.cards & 8)
            self.assertEqual(await self.s.daylight(), chosen)
            await self.s.call(Op.TEST, bytes([1]))
            await self.rejects(Op.DAYLIGHT, bytes([1]), 9)
            await self.s.call(Op.TEST, bytes([0]))
            self.b.hw.fixture_battery(3580)
            await self.rejects(Op.DAYLIGHT, bytes([1]), 7)
            self.b.hw.fixture_battery(3950)
            await self.s.call(Op.RELEASE, b"DROP")
            self.b.close()
            self.b.boot()
            self.s = self.b.connect()
            await self.owner()
            self.assertEqual((await self.s.daylight())["mode"], "manual")

    def test_daylight_report(self):
        dark = bytes.fromhex("02 45 00 00 01 00 08 00 10 00 00 04")
        self.assertEqual(daylight_report(dark)["window_lux"], 0.5)
        for flags in (0, 1, 2, 8, 17, 65 + 8, 65 + 16, 255):
            with self.assertRaises(ProtocolError):
                daylight_report(bytes([2, flags]) + dark[2:])
        for bad in (dark[:11], bytes(12), bytes([1]) + dark[1:], dark[:2]+b"x"+dark[3:]):
            with self.assertRaises(ProtocolError):
                daylight_report(bad)

    async def test_journal(self):
        await self.s.login(NOW)
        await self.rejects(Op.JOURNAL, b"", 4)
        await self.s.call(Op.BIND)
        self.assertEqual((await self.s.journal()).remaining, (1536,) * 4)
        for p in (b"\x04", b"\x00\x01", b"\x03\x04", bytes(3)):
            await self.rejects(Op.JOURNAL, p, 3)
        for value in (True, "1", -1, 4, 1.5):
            with self.assertRaises(ValueError):
                await self.s.journal(value)
        with self.assertRaises(ValueError):
            await self.s.journal(radar=True)
        await self.s.call(Op.CONFIG, Config(mode=2, topics=0x12, options=19).pack())
        fair = await self.s.journal(1)
        self.assertEqual(fair.remaining, (1280, 1440, 1504, 1536))
        self.assertTrue(fair.automatic)
        self.assertFalse(fair.invitation)
        self.assertEqual((await self.s.journal(2)).remaining, (0, 1440, 1504, 1536))
        await self.s.call(Op.CONFIG, Config(mode=4, team=90, options=19).pack())
        self.assertFalse((await self.s.journal()).automatic)
        self.assertFalse((await self.s.journal(3)).invitation)
        self.assertEqual((await self.s.info()).config.mode, 4)
        hand = await self.s.journal(3, radar=True)
        self.assertEqual(hand.remaining, (0, 0, 0, 1536))
        self.assertTrue(hand.invitation)
        self.assertFalse(hand.automatic)
        self.assertEqual((await self.s.info()).config, Config(mode=2, team=90, options=19))
        self.assertTrue((await self.s.next_alert())["hold_right_to_connect"])
        self.b.close()
        self.b.hw.fixture_event(9000)
        self.b.boot()
        self.s = self.b.connect(write_size=20)
        self.assertEqual((await self.s.login(NOW)).count, 1)
        report = await self.s.journal()
        self.assertEqual(report.public()["rule"], "hand")
        self.assertEqual(report.remaining, (0, 0, 0, 1535))
        self.assertTrue(report.invitation)
        await self.s.call(Op.ACK, (await self.s.info()).snapshot)
        self.assertEqual((await self.s.journal()).remaining[-1], 1536)
        await self.s.call(Op.RELEASE, b"DROP")
        self.b.close()
        self.b.boot()
        self.s = self.b.connect()
        await self.owner()
        self.assertEqual((await self.s.journal()).rule, 0)

    async def test_journal_veto(self):
        await self.owner()
        await self.s.call(Op.TEST, b"\x01")
        await self.rejects(Op.JOURNAL, b"\x03", 9)
        await self.s.call(Op.TEST, bytes(1))
        self.b.hw.fixture_battery(3550)
        await self.rejects(Op.JOURNAL, b"\x03", 7)
        self.assertEqual((await self.s.journal()).rule, 0)
        self.b.hw.fixture_battery(3800)
        await self.s.call(Op.PAPER, bytes(5))
        await self.rejects(Op.JOURNAL, b"\x03", 9)
        await self.s.call(Op.ABORT)
        await self.s.journal(1, radar=True)
        self.b.hw.fixture_fail(1)
        await self.rejects(Op.JOURNAL, b"\x03\x02", 6)
        self.assertEqual((await self.s.journal()).rule, 1)
        self.assertEqual((await self.s.info()).config.mode, 0)
        self.assertTrue((await self.s.next_alert())["hold_right_to_connect"])
        self.b.close()
        self.assertEqual(self.b.hw.fixture_mode(), 0)
        self.b.hw.fixture_fail(0)

    def test_journal_codec(self):
        full = bytes([3, 15]) + bytes(8) + bytes([6])
        self.assertTrue(Journal.unpack(full).full)
        self.assertEqual(len(Journal.unpack(full).public()["filtered"]), 4)
        for bad in (full[1:], full+bytes(1), *(full[:i]+b"\xff"+full[i+1:] for i in range(11)),
                    full[:-1]+b"\x07", bytes([1])+full[1:], full[:-1]+b"\x00"):
            with self.assertRaises(ProtocolError):
                Journal.unpack(bad)

    async def test_group_light(self):
        await self.s.login(NOW)
        team = b"\x7b\x00"
        await self.rejects(Op.GROUP_LIGHT, team, 4)
        await self.s.call(Op.BIND)
        for body in (b"", b"x", bytes(2), b"xxx", b"\x10\x27"):
            await self.rejects(Op.GROUP_LIGHT, body, 3)
        for value in (None, 0, 10000, -1, True, "12", 1.5):
            with self.assertRaises(ValueError):
                await self.s.group_light(value)
        await self.rejects(Op.GROUP_LIGHT, team, 5)
        await self.s.call(Op.CONFIG, Config(mode=4, team=123).pack())
        await self.rejects(Op.GROUP_LIGHT, b"\x7c\x00", 5)
        await self.s.call(Op.PAPER, bytes(5))
        await self.rejects(Op.GROUP_LIGHT, team, 9)
        await self.s.call(Op.ABORT)
        await self.s.call(Op.TEST, bytes([1]))
        await self.rejects(Op.GROUP_LIGHT, team, 9)
        await self.s.call(Op.TEST, bytes(1))
        self.b.hw.fixture_lamp(1)
        await self.rejects(Op.GROUP_LIGHT, team, 4)
        self.b.hw.fixture_lamp(0)
        self.b.hw.fixture_battery(3649)
        await self.rejects(Op.GROUP_LIGHT, team, 7)
        self.b.hw.fixture_battery(3800)
        await self.s.call(Op.TIMER, bytes([1]))
        self.b.hw.fixture_tick(49000)
        await self.rejects(Op.GROUP_LIGHT, team, 9)
        await self.s.call(Op.TIMER, bytes(1))
        self.b.hw.fixture_tick(0xFFFFFC00)
        self.assertEqual((await self.s.group_light(123))["duration_ms"], 3000)
        await self.rejects(Op.GROUP_LIGHT, team, 9)
        await self.rejects(Op.JOURNAL, bytes([3]), 9)
        await self.rejects(Op.CALL, bytes([3]), 9)
        await self.rejects(Op.CONFIG, Config().pack(), 9)
        self.assertEqual((await self.s.info()).config.team, 123)
        self.assertEqual(self.b.hw.fixture_photo(), -1)
        self.b.hw.fixture_tick(226)
        self.b.close()
        self.assertEqual(self.b.hw.fixture_photo(), 6750)

    async def test_group_light_veto(self):
        for event in ("abort", "late", "power", "fault", "cancel", "other"):
            self.b = Board()
            self.s = self.b.connect()
            await self.owner()
            await self.s.call(Op.CONFIG, Config(mode=4, team=9999).pack())
            if event == "other":
                await self.s.call(Op.CALL, bytes([1]))
                await self.rejects(Op.GROUP_LIGHT, b"\x0f\x27", 9)
            else:
                await self.s.group_light(9999)
                if event == "abort":
                    await self.s.call(Op.ABORT)
                elif event == "late":
                    self.b.hw.fixture_tick(1251)
                elif event == "power":
                    self.b.hw.fixture_battery(3649)
                elif event == "fault":
                    self.b.hw.fixture_lamp(1)
                else:
                    self.b.hw.fixture_tick(1260)
                    await self.s.call(Op.CONFIG, Config().pack())
            self.b.close()
            self.assertEqual(self.b.hw.fixture_photo(), -1, event)
            self.b.boot()
            self.b.open()
            self.b.close()
            self.assertEqual(self.b.hw.fixture_photo(), -1, event)

    async def test_next(self):
        await self.owner()
        await self.s.call(Op.CONFIG, Config(mode=6).pack())
        self.assertEqual((await self.s.info()).public()["mode"], "独行")
        self.assertEqual((await self.s.next_alert())["band"], 4)
        await self.s.call(Op.TIMER, bytes([5]))
        timer = await self.s.next_alert()
        self.assertTrue(timer["hold_right_to_connect"])
        self.assertEqual((timer["source"], timer["band"]), ("倒计时", 1))
        await self.s.call(Op.TIMER, bytes([0]))
        await self.rejects(Op.AGENDA, agenda_bytes([((NOW // 60 + 16) * 60, 3)]), 4)
        self.b.hw.fixture_epoch(NOW)
        await self.s.set_agenda([((NOW // 60 + 16) * 60, 3)])
        event = await self.s.next_alert()
        self.assertEqual((event["source"], event["band"], event["row"]), ("出发", 2, 1))
        self.assertEqual(event["milliseconds"], 774000)
        await self.rejects(Op.NEXT, b"x", 3)
        for i in range(10):
            b = bytearray([1, 2, 1, 1, *u32(700000), 3])
            if i == 9:
                b.pop()
            else:
                b[i] = 255
                if i in (4, 5):
                    continue
            with self.assertRaises(ProtocolError):
                next_report(b)

    async def test_solo_write_failure(self):
        await self.owner()
        self.b.hw.fixture_fail(1)
        await self.rejects(Op.CONFIG, Config(mode=6).pack(), 6)
        self.assertTrue((await self.s.next_alert())["hold_right_to_connect"])
        self.b.hw.fixture_close()
        self.assertEqual(self.b.hw.fixture_mode(), 6)
        self.b.hw.fixture_fail(0)

    def test_cable_flow(self):
        body = bytearray(44)
        body[0], body[1], body[3], body[40] = 1, 24, 32, 4
        for value in range(256):
            body[41] = value
            valid = {0, 8, 17, 25, 33, 41, 49, 57, 65, 73, 83, 84, 85, 90, 91, 92, 93}
            if value in valid:
                result = health_report(body)
                self.assertEqual(result["usb_samples"], value >> 4)
                self.assertEqual(result["usb_hold"], bool(value & 8))
            else:
                with self.assertRaises(ProtocolError):
                    health_report(body)
        body[41] = 90
        self.assertEqual(health_report(body)["usb_trend"], "接电仍掉电")
        body[3] = 0
        with self.assertRaises(ProtocolError):
            health_report(body)

    async def test_owner_page(self):
        page = KEY + b"YAAR" + bytes([1, 1, 0, 0])
        page += u32(crc(page))
        self.assertTrue(self.b.hw.fixture_owner(page, 1))
        self.assertFalse(self.b.hw.fixture_owner(page, 2))
        for stored in range(8):
            prefix = KEY + b"YAAR" + bytes([1, stored, 0, 0])
            entry = prefix + u32(crc(prefix))
            for expected in range(8):
                self.assertEqual(bool(self.b.hw.fixture_owner(entry, expected)), 1 <= stored <= 6 and stored == expected)
        for i in range(28):
            self.assertFalse(self.b.hw.fixture_owner(page[:i] + bytes([255]) * (28 - i), 1))
            changed = page[:i] + bytes([page[i] ^ 1]) + page[i + 1 :]
            self.assertFalse(self.b.hw.fixture_owner(changed, 1))

    async def test_health_no_hardware(self):
        await self.s.login(NOW)
        h = await self.s.health()
        self.assertFalse(h["rtc_online"])
        self.assertIsNone(h["percent"])
        self.assertEqual(h["epoch"], NOW)
        self.assertIsNone(h["minutes_to_floor"])
        await self.rejects(Op.HEALTH, b"a", 3)
        await self.rejects(Op.GOAL, u32(NOW + 900) + bytes([20]), 4)
        await self.s.call(Op.BIND)
        for target, reserve in (
            (0, 20),
            (NOW, 10),
            (NOW + 299, 10),
            (NOW + 86401, 10),
            (NOW + 600, 51),
        ):
            await self.rejects(Op.GOAL, u32(target) + bytes([reserve]), 3)
        for target, reserve in ((NOW, 0), (0, 30), (True, 30), (NOW, 9), (NOW, 51)):
            with self.assertRaises(ValueError):
                await self.s.goal(target, reserve)
        active = await self.s.goal(NOW + 480 * 60, 25)
        self.assertEqual(active["until"], NOW + 28800)
        self.assertFalse(active["stored"])
        self.assertTrue(active["write_pending"])
        self.assertEqual(active["stage"], "按原设置")
        self.assertIsNone((await self.s.goal())["until"])
        await self.s.goal(NOW + 300, 10)
        await self.s.call(Op.CLOCK, u32(NOW + 300))
        self.assertIsNone((await self.s.health())["until"])

    def test_agenda_codec(self):
        self.assertEqual(appointment("2026-12-23T12:20+08:00,5"), appointment("2026-12-23T04:20Z,5"))
        for text in ["2026-12-23T12:20,5", "2026-02-29T04:20Z,5", "2026-12-23T04:20Z,8",
                     "2026-12-23T12:20+08:70,5", "2026-12-23T12:20+24:00,5"]:
            with self.assertRaises(argparse.ArgumentTypeError):
                appointment(text)
        at = NOW + 54
        for rows in (None, [None], [(at, 0)] * 6, [(at, False)], [(at, 4)], [(at, 3)],
                     [(at+1, 0)], [(at, 0), (at, 0)], [(at, 0), (at+86460, 0)]):
            with self.assertRaises(ValueError):
                agenda_bytes(rows, issued=NOW)
        ok = bytearray([1, 1]) + bytearray(agenda_bytes([(at, 0)])) + u32(NOW) + bytes(4) + u32(NOW)
        self.assertEqual(agenda_report(ok)["rows"][0]["start"], at)
        for offset, bits in [(0, 1), (1, 64), (5, 128), (7, 9), (10, 8), (17, 32), (20, 128)]:
            bad = ok.copy()
            bad[offset] ^= bits
            with self.assertRaises(ProtocolError):
                agenda_report(bad)
        ok[17] = ok[19] = 1
        with self.assertRaises(ProtocolError):
            agenda_report(ok)

    async def test_agenda_session(self):
        await self.s.login(NOW)
        await self.rejects(Op.AGENDA_INFO, b"", 4)
        await self.rejects(Op.AGENDA, bytes(11), 4)
        await self.s.call(Op.BIND)
        rows = [(NOW+54+i*60, lead) for i, lead in zip([7,19,270,773,1447], [5,15,30,0,45])]
        raw = agenda_bytes(rows, True, NOW)
        self.assertEqual(raw.hex(), "88c3c9510c07fea0602cf4")
        await self.rejects(Op.AGENDA, raw, 4)
        await self.rejects(Op.AGENDA_INFO, b"x", 3)
        await self.rejects(Op.AGENDA, raw[:-1], 3)
        self.b.hw.fixture_epoch(NOW)
        result = await self.s.set_agenda(rows, True)
        self.assertTrue(result["motor_only"] and result["rtc_backup"])
        self.assertEqual(len(self.b.frames[-2]), 20)
        self.assertEqual(len(result["rows"]), 5)
        await self.s.call(Op.CONFIG, Config(mode=2, brightness=111).pack())
        self.b.close()
        self.b.hw.fixture_epoch(rows[0][0]-300)
        self.b.boot()
        self.b.hw.fixture_epoch(rows[0][0])
        self.s = self.b.connect()
        await self.s.login(False)
        result = await self.s.set_agenda(rows, True)
        self.assertEqual(result["issued"], NOW)
        self.assertEqual(result["rows"][0]["departure"], "已发起")
        self.assertEqual(result["rows"][0]["opening"], "已发起")
        self.assertEqual(result["rows"][1]["departure"], "已错过")
        info, data = await self.s.download()
        self.assertEqual((info.count, data), (0, b""))
        await self.s.call(Op.PAPER, bytes(5))
        await self.rejects(Op.AGENDA, bytes(11), 9)
        await self.rejects(Op.AGENDA_INFO, b"", 9)
        await self.s.call(Op.ABORT)
        self.assertFalse((await self.s.set_agenda([]))["rows"])
        await self.s.set_agenda(rows[2:], False)
        await self.s.call(Op.RELEASE, b"DROP")
        self.b.close()
        self.b.boot()
        self.s = self.b.connect()
        await self.owner()
        self.assertFalse((await self.s.agenda())["rows"])

    async def test_handshake(self):
        await self.owner()
        self.assertEqual(
            self.b.frames[0].hex(),
            "01"
            + hmac.digest(
                KEY, b"YA\x01\x01\x01" + bytes(range(12)) + u32(1) + u32(0) + b"\x01", "sha256"
            )[:16].hex(),
        )
        self.assertEqual((await self.s.info()).config, Config())
        for _ in range(3):
            self.assertEqual(self.b.request(self.b.frames[0]), b"\xe0\x02")
        self.assertTrue(self.b.hw.fixture_closed())
        with self.assertRaises(ProtocolError):
            await self.s.info()
        self.b.close()
        self.s = self.b.connect()
        self.assertEqual(self.b.request(self.b.frames[0]), b"\xe0\x02")
        self.assertTrue((await self.s.login(NOW)).bound)
        self.b.close()
        with self.assertRaises(ProtocolError):
            await Session(self.b.open(), KEY[::-1], self.b.exchange).login(NOW)
        with self.assertRaises(ValueError):
            Session(self.b.open(), bytes(16), self.b.exchange)

    async def test_interrupted_reply(self):
        await self.owner()
        for cut in ("truncate", "changed", "stale", "lost"):
            self.b.close()
            s = self.b.connect()
            await s.login(NOW)

            async def interrupt(frame):
                reply = self.b.request(frame)
                if cut == "truncate":
                    return reply[:22]
                if cut == "changed":
                    return reply[:9] + bytes([reply[9] ^ 1]) + reply[10:]
                if cut == "stale":
                    return stale
                raise TimeoutError

            stale = await self.b.exchange(bytes(17))
            s._exchange = interrupt
            with self.assertRaises((ProtocolError, TimeoutError)):
                await s.info()
            before = len(self.b.frames)
            with self.assertRaises(ProtocolError):
                await s.info()
            self.assertEqual(len(self.b.frames), before)

    async def test_bind_and_restore(self):
        await self.s.login(NOW)
        await self.rejects(Op.CONFIG, Config().pack(), 4)
        self.b.hw.fixture_fail(1)
        await self.rejects(Op.BIND, b"", 6)
        self.assertFalse((await self.s.info()).bound)
        self.b.hw.fixture_fail(0)
        await self.s.call(Op.BIND)
        state = await self.s.info()
        seed = self.s.seed(state)
        self.assertEqual(eid(seed, NOW), state.identity)
        self.assertNotIn("salt", state.public())
        self.assertEqual(state.image_limit, 0x61000)
        await self.s.call(Op.CLOCK, u32(NOW + 1800))
        self.assertEqual((await self.s.info()).identity, eid(seed, NOW + 1800))
        await self.rejects(Op.CLOCK, u32(0), 3)
        await self.rejects(Op.BIND, b"", 4)
        await self.rejects(Op.CONFIG, b"\x04" + Config().pack()[1:], 3)
        await self.rejects(Op.CONFIG, b"\x05" + Config().pack()[1:], 3)
        await self.rejects(Op.CONFIG, b"\xff" * 11, 3)
        cfg = Config(mode=4, team=2468, options=22, topics=65, color=5, timer=40, brightness=244)
        self.b.hw.fixture_fail(1)
        await self.rejects(Op.CONFIG, cfg.pack(), 6)
        self.assertEqual((await self.s.info()).config, state.config)
        self.b.hw.fixture_fail(0)
        await self.s.call(Op.CONFIG, cfg.pack())
        self.assertEqual(self.b.hw.fixture_mode(), 1)
        self.assertEqual((await self.s.info()).config, cfg)
        await self.s.call(Op.CALL, b"\x03")
        self.b.close()
        self.assertEqual(self.b.hw.fixture_mode(), 4)
        self.b.boot()
        self.s = self.b.connect()
        state = await self.s.login(NOW + 1850)
        self.assertEqual(state.config, cfg)
        self.assertEqual(eid(seed, NOW + 1850), state.identity)
        await self.s.call(Op.RELEASE, b"DROP")
        await self.rejects(Op.BIND, b"", 9)
        self.b.close()
        self.b.boot()
        self.s = self.b.connect()
        await self.owner()
        self.assertNotEqual(seed, self.s.seed(await self.s.info()))

    async def test_durable_ack(self):
        await self.owner()
        self.b.close()
        for i in range(28):
            self.b.hw.fixture_event(3000 * i)
        self.b.boot()
        self.s = self.b.connect()
        snap = await self.s.login(NOW + 100)
        self.assertEqual(snap.count, 28)
        await self.rejects(Op.RELEASE, b"DROP", 5)
        for pos in (0, 4, 6):
            stale = bytearray(snap.snapshot)
            stale[pos] ^= 1
            await self.rejects(Op.ACK, bytes(stale), 5)
        info, raw = await self.s.download()
        self.assertEqual(crc(raw), info.digest)
        self.assertEqual([r["epoch"] for r in records(raw)], list(range(NOW, NOW + 84, 3)))
        log = {}

        async def save(batch):
            data = base64.b64decode(batch["data"])
            receipt = {k: batch[k] for k in ("unit", "generation", "count", "crc")}
            receipt["sha256"] = hashlib.sha256(data).hexdigest()
            log[(batch["unit"], batch["generation"])] = data
            return receipt

        async def bad_receipt(batch):
            return {**await save(batch), "count": 0}

        with self.assertRaises(ProtocolError):
            await self.s.sync(bad_receipt)
        self.b.close()
        self.b.boot()
        self.s = self.b.connect()
        self.assertEqual((await self.s.login(NOW + 200)).snapshot, snap.snapshot)
        self.b.hw.fixture_fail(1)
        with self.assertRaises(DeviceError):
            await self.s.sync(save)
        self.assertEqual((await self.s.info()).count, 28)
        self.b.hw.fixture_fail(0)
        self.assertEqual(await self.s.sync(save), 28)
        self.assertEqual(len(log), 1)
        self.assertEqual(await self.s.sync(save), 0)
        self.b.close()
        self.b.boot()
        self.s = self.b.connect()
        state = await self.s.login(NOW + 300)
        self.assertEqual((state.generation, state.count), (snap.generation + 1, 0))

    async def test_offline_copy_and_safe_retry(self):
        await self.owner()
        self.b.close()
        self.b.hw.fixture_event(9000)
        self.s = self.b.connect()
        await self.s.login(NOW + 12)
        with TemporaryDirectory() as folder:

            async def persist(batch):
                return save_offline(batch, Path(folder))

            self.assertEqual(await self.s.sync(persist, clear=False), 1)
            self.assertEqual((await self.s.info()).count, 1)
            self.assertEqual(await self.s.sync(persist, clear=False), 1)
            [path] = Path(folder).iterdir()
            body = path.read_bytes()
            self.assertEqual(json.loads(body)["rows"][0]["epoch"], NOW + 9)
            path.write_bytes(body[:100])
            with self.assertRaises(OSError):
                await self.s.sync(persist)
            self.assertEqual((await self.s.info()).count, 1)
            path.write_bytes(body)
            self.assertEqual(await self.s.sync(persist), 1)
            self.assertEqual((await self.s.info()).count, 0)

    async def test_busy_att(self):
        b = self.b

        class Radio:
            async def write_gatt_char(self, char, frame, response):
                assert response
                self.wait = True
                self.result = b.request(bytes(frame))

            async def read_gatt_char(self, char, use_cached):
                assert not use_cached
                if self.wait:
                    self.wait = False
                    return b"\0"
                return self.result

        self.s._exchange = Transport(Radio(), object()).exchange
        await self.owner()
        self.assertEqual(len(b.frames), 5)

    async def test_two_cards_and_minimum_mtu(self):
        await self.owner()
        a = random.Random(42).randbytes(5000)
        b = bytes(i ^ 255 for i in a)
        await self.s.put_card(0, a)
        self.assertLessEqual(max(map(len, self.b.frames)), 20)
        await self.rejects(Op.SHOW, b"\0", 4)
        await self.s.call(Op.PANEL, b"\x01")
        await self.s.call(Op.SHOW, b"\0")
        self.assertEqual((await self.s.info()).screen, 1)
        proof = await self.s.screen_info()
        self.assertTrue(proof["target"])
        self.assertFalse(proof["confirmed"])
        self.assertEqual(proof["crc"], crc(a))
        await self.rejects(Op.SCREEN_INFO, bytes(1), 3)
        await self.s.call(Op.PAPER, b"\0" + u32(crc(b)))
        await self.s.call(Op.PUT, a[:11])
        await self.rejects(Op.CONFIG, Config().pack(), 9)
        await self.rejects(Op.SAVE, b"", 4)
        self.b.close()
        self.b.boot()
        self.s = self.b.connect(write_size=244)
        self.assertEqual((await self.s.login(NOW)).cards, 9)
        self.assertEqual(await self.s.get_card(0), a)
        await self.s.put_card(1, b)
        self.assertEqual(max(map(len, self.b.frames)), 244)
        await self.s.call(Op.PAPER, b"\0" + u32(crc(b)))
        await self.s._send(Op.PUT, a)
        await self.rejects(Op.SAVE, b"", 8)
        self.assertEqual(await self.s.get_card(0), a)
        self.assertEqual(await self.s.get_card(1), b)
        await self.s.call(Op.ERASE, b"\x01")
        self.assertEqual((await self.s.info()).cards, 9)
        await self.s.call(Op.RELEASE, b"DROP")
        self.b.close()
        self.b.boot()
        self.s = self.b.connect()
        await self.owner()
        self.assertEqual((await self.s.info()).cards, 0)
        await self.rejects(Op.PAGE_READ, bytes(3), 4)

    async def test_upgrade_transport(self):
        self.b = Board(2)
        self.s = self.b.connect(write_size=244)
        await self.owner()
        img = u32(0x96F3B83D) + random.Random(77).randbytes(8099)
        meta = b"\x02" + u32(len(img)) + u32(crc(img))
        with self.assertRaises(ValueError):
            await self.s.update("AK50", img)
        await self.rejects(Op.UPGRADE, b"\x01" + meta[1:], 3)
        await self.rejects(Op.UPGRADE, b"\x02" + u32(0x61001) + meta[-4:], 10)
        self.b.hw.fixture_plug(4150, 0)
        await self.rejects(Op.TEST, b"\x04", 7)
        await self.rejects(Op.UPGRADE, meta, 7)
        self.b.hw.fixture_plug(4150, 1)
        await self.s.call(Op.UPGRADE, meta)
        self.b.hw.fixture_plug(4150, 0)
        await self.rejects(Op.SEND, img[:50], 7)
        self.assertEqual((await self.s.info()).job, 0)
        self.b.hw.fixture_battery(3670)
        await self.rejects(Op.UPGRADE, meta, 7)
        self.b.hw.fixture_battery(3850)
        await self.s.call(Op.UPGRADE, meta)
        await self.s.call(Op.SEND, img[:100])
        await self.rejects(Op.APPLY, b"", 4)
        self.assertEqual((await self.s.info()).progress, 100)
        self.b.hw.fixture_battery(3410)
        await self.rejects(Op.SEND, img[:100], 7)
        self.assertFalse((await self.s.info()).job)
        self.b.hw.fixture_battery(3850)
        await self.s.call(Op.UPGRADE, meta)
        await self.s.call(Op.ABORT)
        await self.rejects(Op.APPLY, b"", 4)
        await self.s.call(Op.UPGRADE, meta)
        await self.s._send(Op.SEND, img[::-1])
        await self.rejects(Op.APPLY, b"", 8)
        await self.s.update("EF47", img)
        self.assertTrue((await self.s.info()).flags & 128)
        await self.rejects(Op.UPGRADE, meta, 9)
