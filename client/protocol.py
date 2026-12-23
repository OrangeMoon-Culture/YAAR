"""YAAR v1 central. An exchange writes once and awaits the stable, complete ATT read.

If a reply is lost, abandon the session. A retry starts with a fresh challenge
and a fresh snapshot, never an optimistic replay of a destructive command.
"""
from __future__ import annotations
import base64
import binascii
from dataclasses import dataclass, asdict
import hashlib
import hmac
import struct
import time
from enum import IntEnum

SERVICE = "56934110-6497-4a4c-8f17-2d452fd4db7b"
CONTROL = "56934111-6497-4a4c-8f17-2d452fd4db7b"
from .models import MODELS
MODES = ["暂停", "信标", "雷达", "同频", "组队", "灯塔", "独行"]
KINDS = ["无效", "相遇", "贴贴", "队友", "灯塔", "书签", "计时"]
ERRORS = [
    "成功",
    "命令不支持",
    "凭据无效或会话过期",
    "参数错误",
    "当前状态不允许",
    "批次已变化或尚有记录",
    "读写失败",
    "请先充电",
    "校验错误",
    "设备正忙",
    "镜像不匹配",
]


class Op(IntEnum):
    AUTH = 1
    INFO = 2
    CLOCK = 3
    BIND = 4
    CONFIG = 5
    LOCATE = 6
    TIMER = 7
    CALL = 8
    READ = 16
    ACK = 17
    RELEASE = 18
    PAPER = 32
    PUT = 33
    SAVE = 34
    SHOW = 35
    PANEL = 36
    ERASE = 37
    PAGE_READ = 38
    SCREEN_INFO = 39
    UPGRADE = 48
    SEND = 49
    APPLY = 50
    ABORT = 51
    TEST = 64
    HEALTH = 65
    GOAL = 66
    LAMP_CHECK = 67
    AGENDA = 68
    AGENDA_INFO = 69
    NEXT = 70
    GROUP_LIGHT = 71
    JOURNAL = 72
    DAYLIGHT = 73


class ProtocolError(Exception):
    """Do not issue any more writes over this connection."""


class DeviceError(Exception):
    def __init__(self, op, code):
        self.op, self.code = op, code
        super().__init__(f"{op.name} / {ERRORS[code] if code<len(ERRORS) else code}")


def u32(n):
    return struct.pack("<I", n)


def mac(key, data):
    return hmac.digest(key, data, "sha256")


def crc(data):
    return binascii.crc32(data)


def eid(seed, epoch):
    return mac(seed, b"EID" + u32(epoch // 1800))[:6]


def unit_id(seed):
    return hashlib.sha256(b"YAAR1" + seed).hexdigest()[:24]


@dataclass(frozen=True)
class Config:
    mode: int = 1
    effect: int = 0
    brightness: int = 90
    options: int = 18
    team: int = 0
    topics: int = 0
    color: int = 0
    timer: int = 25
    anchor: int = 0

    def pack(self):
        if (
            not all(type(i) is int for i in asdict(self).values())
            or self.mode not in range(7)
            or self.effect not in range(3)
            or not 1 <= self.brightness <= 255
            or self.color not in range(8)
            or not 0 <= self.team <= 9999
            or (self.mode == 4 and not self.team)
            or not 1 <= self.timer <= 180
            or self.options not in range(256)
            or self.topics not in range(256)
            or not 0 <= self.anchor <= 65535
            or (self.mode == 5 and not self.anchor)
        ):
            raise ValueError("检查模式、亮度、组号、灯塔编号和计时范围")
        return struct.pack(
            "<BBB HBBHH",
            self.mode + 16 * self.effect,
            self.brightness,
            self.options,
            self.team,
            self.topics,
            self.color,
            self.timer,
            self.anchor,
        )

    @classmethod
    def unpack(cls, b):
        return cls(b[0] & 15, b[0] >> 4, *struct.unpack("<BBHBBHH", b[1:]))


@dataclass(frozen=True)
class Info:
    model: int
    version: str
    flags: int
    mv: int
    count: int
    generation: int
    digest: int
    epoch: int
    identity: bytes
    salt: bytes
    config: Config
    cards: int
    faults: int
    timer_left_ms: int
    image_limit: int
    job: int
    screen: int
    progress: int
    dropped: int

    @classmethod
    def unpack(cls, b):
        if len(b) != 76 or b[0] != 1 or b[1] not in MODELS:
            raise ProtocolError("状态版本或长度不匹配")
        return cls(
            b[1],
            ".".join(map(str, b[2:5])),
            *struct.unpack("<BHHIII6s16s", b[5:44]),
            Config.unpack(b[44:55]),
            *struct.unpack("<BHIIBBII", b[55:]),
        )

    @property
    def bound(self):
        return bool(self.flags & 1)

    @property
    def snapshot(self):
        return struct.pack("<IHI", self.generation, self.count, self.digest)

    def public(self):
        obj = asdict(self)
        for field in ("identity", "salt"):
            del obj[field]
        obj.update(
            model=MODELS[self.model],
            connected=True,
            bound=self.bound,
            mode=MODES[self.config.mode],
            lamp_held=bool(self.cards & 32),
            usb_light_limit=bool(self.cards & 64),
            ring_cold_limited=bool(self.cards & 16),
            ring_rail_fault=bool(self.faults & 4096),
            haptic_fault=bool(self.faults & 8192),
            window_fault=bool(self.faults & 16384),
            lamp_driver_fault=bool(self.faults & 2),
        )
        return obj


DAYLIGHT = ("manual", "adapt", "cover")


def daylight_report(data):
    """Transient E1 exposure report. Never infer wear or room brightness."""
    if len(data) != 12:
        raise ProtocolError("感光状态长度异常")
    mode, flags, cap, target, wide, detail, age, errors, sample = struct.unpack("<4B3H2B", data)
    fresh, lit, folded, saturated, fault, unstable, running = (
        bool(flags & (1 << i)) for i in range(7)
    )
    if (
        mode >= len(DAYLIGHT)
        or flags >= 128
        or (not mode and (flags & ~16 or cap != 255 or target != 255))
        or (folded and (mode != 2 or cap or target))
        or (fresh and (age > 1800 or not running or fault))
        or (not fresh and (age != 65535 or wide or detail or lit or saturated or unstable))
        or (saturated and unstable)
        or (saturated != (max(wide, detail) >= 65000))
        or (mode and fault and (cap or target))
    ):
        raise ProtocolError("感光读数和状态标志矛盾")
    clean = fresh and not (lit or saturated or unstable)
    nominal = detail * 0.0672 if wide < 100 else wide * 0.5376
    return dict(
        mode=DAYLIGHT[mode], cap=cap, target=target, sampling=running, clean=clean,
        folded=folded, illuminated=lit, saturated=saturated, unstable=unstable,
        fault=fault, errors=errors, sample=sample,
        age_ms=age if fresh else None, counts=[wide, detail] if fresh else None,
        window_lux=round(nominal, 1) if clean and nominal < 1000 else None,
        strong=clean and nominal >= 1000,
    )


RULES = ("ordered", "fair", "topics", "hand")
RULE_LABELS = ("顺序收录", "展会留位", "话题优先", "只记主动")
TIERS = ("普通路过", "话题匹配", "自动贴贴、队友和灯塔", "手动贴贴、书签和计时")


@dataclass(frozen=True)
class Journal:
    rule: int
    held: int
    remaining: tuple[int, int, int, int]
    automatic: bool
    invitation: bool
    full: bool
    io_error: bool

    @classmethod
    def unpack(cls, b):
        if len(b) != 11:
            raise ProtocolError("收录状态长度异常")
        rule, held, *values, flags = struct.unpack("<BB4HB", b)
        available = values[3]
        if rule > 3 or held > 15 or flags > 15 or available > 1536:
            raise ProtocolError("收录状态异常")
        expected = [available] * 4
        if rule:
            expected = [max(0, available - n) for n in (256, 96, 32, 0)]
        if rule >= 2:
            expected[0] = 0
        if rule == 3:
            expected[:3] = [0, 0, 0]
        if (
            values != expected
            or bool(flags & 4) != (available == 0)
            or (flags & 1 and (not values[2] or flags & 8))
            or (flags & 2 and rule != 3)
        ):
            raise ProtocolError("收录余量或状态标志矛盾")
        return cls(rule, held, tuple(values), *(bool(flags & (1 << k)) for k in range(4)))

    def public(self):
        return {
            "rule": RULES[self.rule],
            "label": RULE_LABELS[self.rule],
            "filtered": [label for i, label in enumerate(TIERS) if self.held & (1 << i)],
            "shared_capacity_do_not_add": dict(zip(TIERS, self.remaining)),
            "automatic": self.automatic,
            "hand_lock": self.invitation,
            "full": self.full,
            "io_error": self.io_error,
        }


TREND_REASONS = (
    "参考区间可用",
    "需要约十分钟稳定放电",
    "未检测到电量计",
    "与独立电压读数不符",
    "已接入 USB",
    "供电受限",
    "两种放电估算不一致",
    "读数跳变，正在重新收集",
    "变化太小",
    "电池电压偏低，请先充电",
)


LEADS = (0, 3, 5, 10, 15, 20, 30, 45)


def agenda_bytes(rows, motor_only=False, issued=None):
    """Ordered (start UTC seconds, advance minutes) pairs. Empty rows revoke."""
    if type(motor_only) is not bool or not isinstance(rows, (list, tuple)) or len(rows) > 5:
        raise ValueError("行程最多五场")
    if not rows:
        if motor_only:
            raise ValueError("清除行程时无需选择振动")
        return bytes(11)
    if issued is not None and (type(issued) is not int or not 1704067200 <= issued < 4102444800):
        raise ValueError("请先校时")
    data = bytearray(11)
    prev = first = high = 0
    for i, row in enumerate(rows):
        if not isinstance(row, (tuple, list)) or len(row) != 2:
            raise ValueError("每场须填写时刻和提前分钟数")
        start, lead = row
        if (type(start) is not int or not 1704067200 <= start < 4102444800 or start % 60
                or type(lead) is not int or lead not in LEADS):
            raise ValueError("请用整分钟，提前量可选 " + "、".join(map(str, LEADS)))
        if issued is not None and (start - lead * 60 < issued + 15 or start > issued + 172800):
            raise ValueError(f"第 {i+1} 场提醒需至少留出 15 秒，开场须在今后 48 小时内")
        code = LEADS.index(lead)
        if not i:
            first = start
            data[0:4] = u32(start // 60 | code << 27 | int(motor_only) << 30)
        else:
            if start <= prev or start - first > 86400:
                raise ValueError("开场时间须依次递增，首尾不能超过 24 小时")
            value = (start - first) // 60 | code << 11
            data[3 + i] = value & 255
            high |= (value >> 8) << (6 * (i - 1))
        prev = start
    data[8:] = high.to_bytes(3, "little")
    return bytes(data)


def next_report(b):
    if len(b) != 9:
        raise ProtocolError("下一次提醒应答长度错误")
    version, band, kind, row, ms, flags = struct.unpack("<BBBBIB", b)
    scheduled = kind in (1, 2)
    maximum = 172800000 if scheduled else 10800000 if kind == 3 else 0
    expected = 4 if not maximum else 1 if ms <= 300000 else 2 if ms <= 900000 else 3
    if (version != 1 or kind > 5 or flags > 7 or ms > maximum or band != expected
            or (row not in range(1, 6) if scheduled else row != 0)):
        raise ProtocolError("下一次提醒的类型、灯位或剩余时间不一致")
    return {
        "source": ["暂无提醒", "出发", "开场", "倒计时", "时钟失效", "行程异常"][kind],
        "row": row or None,
        "milliseconds": ms if maximum else None,
        "band": band,
        "response": ["五分钟内 · 一振", "十五分钟内 · 两振", "超过十五分钟 · 三振",
                     "无法给出时间 · 两次分开的振动"][band - 1],
        "lights": bool(flags & 2),
        "motor": bool(flags & 1),
        "hold_right_to_connect": bool(flags & 4),
    }


def agenda_report(b):
    if len(b) != 25 or b[0] != 1:
        raise ProtocolError("行程格式不匹配")
    flags, raw, issued, sent, missed, now = struct.unpack("<B11sIHHI", b[1:])
    if (bool(flags & 1) != (1704067200 <= now < 4102444800 and not flags & 64)
            or flags & 2 and not flags & 1):
        raise ProtocolError("时钟状态冲突")
    header = int.from_bytes(raw[:4], "little")
    motor_only = bool(header & (1 << 30))
    rows = []
    if issued:
        first = (header & 0x7ffffff) * 60
        rows.append((first, LEADS[(header >> 27) & 7]))
        high = int.from_bytes(raw[8:], "little")
        for i in range(4):
            row = raw[4 + i] | ((high >> (6 * i)) & 63) << 8
            if row:
                rows.append((first + 60 * (row & 2047), LEADS[row >> 11]))
    try:
        check = agenda_bytes(rows, motor_only, issued or None)
    except ValueError as exc:
        raise ProtocolError("行程回读损坏") from exc
    mask = sum((33 if lead else 1) << i for i, (_, lead) in enumerate(rows))
    if raw != check or sent & missed or (sent | missed) & ~mask:
        raise ProtocolError("行程回读或进度异常")

    def status(i):
        return "已发起" if sent & 1 << i else "已错过" if missed & 1 << i else "待提醒"

    return {
        "epoch": now, "issued": issued or None, "motor_only": motor_only,
        "clock_ok": bool(flags & 1), "rtc_backup": bool(flags & 2),
        "error": bool(flags & 4), "paused": bool(flags & 8),
        "motor_available": bool(flags & 16), "lights_available": bool(flags & 32),
        "clock_conflict": bool(flags & 64), "cleanup_pending": bool(flags & 128),
        "rows": [
            {"start": start, "lead": lead, "departure": status(i+5) if lead else None, "opening": status(i)}
            for i, (start, lead) in enumerate(rows)
        ],
    }


def screen_report(b):
    if len(b) != 16 or b[0] != 1 or b[1] > 5 or b[2] > 1 or b[3] > 15:
        raise ProtocolError("屏幕回执版本或长度不符")
    stage, page, flags = b[1:4]
    present, approved, restored, white = (bool(flags & bit) for bit in (1, 2, 4, 8))
    serial, checksum, remaining = struct.unpack_from("<III", b, 4)
    if (
        remaining > 180000
        or (not present and (flags or serial or checksum or stage not in (0, 4)))
        or (restored and not approved)
        or (stage == 3 and (not approved or restored))
        or (stage == 0 and present and not restored)
        or (stage == 4 and present)
        or (white and checksum != crc(bytes([255]) * 5000))
    ):
        raise ProtocolError("屏幕回执与存档状态不一致")
    return dict(
        stage=stage,
        page=page,
        target=present,
        confirmed=approved,
        restored=restored,
        white=white,
        revision=serial,
        crc=checksum,
        remaining_ms=remaining,
    )


def health_report(b):
    if len(b) != 44 or b[0] != 1 or b[2] > 2 or b[40] >= len(TREND_REASONS):
        raise ProtocolError("仪表状态版本或长度不匹配")
    flags, meta = b[1], b[3]
    meter, trend = bool(flags & 8), bool(flags & 64)
    flow, hold, samples = b[41] & 7, bool(b[41] & 8), b[41] >> 4
    states = ("暂无判断", "观察中", "接电仍掉电", "电量上升", "电量变化很小", "趋势不稳定")

    def number(i):
        return int.from_bytes(b[i : i + 2], "little")

    def epoch(i):
        return int.from_bytes(b[i : i + 4], "little") or None

    if (
        (b[41] and not meta & 32)
        or flow >= len(states)
        or samples > 5
        or (flow and (not flags & 16 or flags & 32 or b[40] != 4 or b[23]))
        or (flow != 0 if not samples else flow != 1 if samples < 5 else flow < 2)
        or (flow == 2 and not hold)
        or (flags & 16 and not meter)
        or number(6) > 25600
        or b[23] > 11
        or (trend and (not meter or b[40] or not flags & 16))
        or (trend and (not number(16) or number(16) > number(18) or number(24) > number(26)))
    ):
        raise ProtocolError("仪表数据不一致")
    return dict(
        simulated=bool(meta & 2),
        usb=bool(meta & 32),
        usb_trend=states[flow],
        usb_hold=hold,
        usb_samples=samples,
        rtc_online=bool(flags & 1),
        clock_valid=bool(flags & 2),
        clock_conflict=bool(meta & 16),
        board_c=struct.unpack_from("b", b, 10)[0] if flags & 4 else None,
        matched=bool(flags & 16),
        gauge_mv=number(4) if meter else None,
        percent=round(number(6) / 256, 2) if meter and flags & 16 else None,
        sample_age_s=number(20) if meter else None,
        samples=b[23],
        window_rate=number(34) / 100 if b[23] == 11 else None,
        gauge_rate=number(42) / 100 if b[23] == 11 else None,
        epoch=epoch(36),
        until=epoch(12),
        reserve=b[22],
        budget=number(32) / 100 if epoch(12) and flags & 16 else None,
        stage=("按原设置", "平衡", "保留电量")[b[2]],
        estimate=TREND_REASONS[b[40]],
        minutes_to_floor=[number(24) // 15 * 15, (number(26) + 14) // 15 * 15]
        if trend and epoch(12)
        else None,
        stored=bool(flags & 128),
        write_pending=bool(meta & 64),
        goal_restored=bool(meta & 4),
        timer_restored=bool(meta & 8),
    )


def records(data):
    for mine, peer, stamp, db, kind, topic, aux in struct.iter_unpack("<6s6sIbBBB", data):
        yield dict(
            mine=mine.hex(),
            peer=peer.hex(),
            epoch=stamp or None,
            rssi=db,
            kind=kind,
            topic=topic,
            aux=aux,
        )


class Session:
    def __init__(self, hello, key, exchange, write_size=20):
        if len(hello) != 20 or hello[:2] != b"y\x01" or hello[2] not in MODELS or hello[3]:
            raise ProtocolError("设备握手格式不符，请重新连接")
        if len(key) != 16 or key in (bytes(16), b"\xff" * 16):
            raise ValueError("需要随设备生成的 32 位十六进制归属码")
        if write_size < 20:
            raise ProtocolError("ATT 数据空间过小")
        self.model = hello[2]
        self._nonce = bytes(hello[4:])
        if self._nonce in (bytes(16), b"\xff" * 16):
            raise ProtocolError("挑战值无效")
        self._key = key
        self._seq = 0
        self._exchange = exchange
        self._max = min(write_size, 244) - 9
        self._poisoned = False

    def _tag(self, role, data):
        return mac(
            self._key, b"YA\x01" + bytes([self.model, role]) + self._nonce + u32(self._seq) + data
        )

    async def call(self, op, payload=b""):
        if self._poisoned or (op == Op.AUTH) != (self._seq == 0):
            raise ProtocolError("请求次序不符，请重新连接")
        if len(payload) > self._max:
            raise ValueError("写入超出协商的 ATT 长度")
        frame = bytes([op]) + payload
        req = frame + self._tag(1, frame)[: 16 if self._seq == 0 else 8]
        self._poisoned = True
        result = bytes(await self._exchange(req))
        if result == b"\xe0\x02":
            raise ProtocolError("归属码无效或会话过期，请重新连接")
        if (
            not 22 <= len(result) <= 244
            or result[0] != op
            or result[2:6] != u32(self._seq)
            or not hmac.compare_digest(result[-16:], self._tag(2, result[:-16])[:16])
        ):
            raise ProtocolError("设备应答校验失败，请重新连接后核对状态")
        self._poisoned = False
        self._seq += 1
        if result[1]:
            raise DeviceError(op, result[1])
        return result[6:-16]

    async def login(self, epoch=None):
        await self.call(Op.AUTH)
        if epoch is not False:
            await self.call(Op.CLOCK, u32(int(time.time()) if epoch is None else epoch))
        return await self.info()

    async def info(self):
        state = Info.unpack(await self.call(Op.INFO))
        if state.model != self.model or state.count > 1536:
            raise ProtocolError("状态损坏")
        return state

    async def screen_info(self):
        return screen_report(await self.call(Op.SCREEN_INFO))

    async def journal(self, rule=None, *, radar=False):
        """Read or atomically choose a collection rule and optionally select radar."""
        if type(radar) is not bool or (rule is None and radar):
            raise ValueError("切换到雷达需同时指定收录规则")
        if rule is not None and (type(rule) is not int or not 0 <= rule < len(RULES)):
            raise ValueError("未知收录规则")
        body = b"" if rule is None else bytes([rule]) + (bytes([2]) if radar else b"")
        report = Journal.unpack(await self.call(Op.JOURNAL, body))
        if rule is not None and report.rule != rule:
            raise ProtocolError("保存后的收录规则不符，请重新连接核对")
        return report

    async def daylight(self, mode=None):
        if self.model not in (5, 6):
            raise ValueError("当前板型没有感光窗")
        if mode is not None and (type(mode) is not int or not 0 <= mode < len(DAYLIGHT)):
            raise ValueError("感光选项无效")
        result = daylight_report(await self.call(Op.DAYLIGHT, b"" if mode is None else bytes([mode])))
        if mode is not None and result["mode"] != DAYLIGHT[mode]:
            raise ProtocolError("保存后的感光模式不符，请重连核对")
        return result

    async def group_light(self, team: int):
        """Schedule the 8 s light cue only. End this session immediately on success."""
        if type(team) is not int or not 1 <= team <= 9999:
            raise ValueError("请填写 1 至 9999 的小队号")
        reply = await self.call(Op.GROUP_LIGHT, struct.pack("<H", team))
        if reply != struct.pack("<HHH", 8000, 1250, 3000):
            raise ProtocolError("合照灯光应答异常，请断开连接，灯光可能已启动")
        return dict(countdown_ms=8000, disconnect_ms=1250, duration_ms=3000)

    async def next_alert(self):
        return next_report(await self.call(Op.NEXT))

    async def agenda(self):
        return agenda_report(await self.call(Op.AGENDA_INFO))

    async def set_agenda(self, rows, motor_only=False):
        data = agenda_bytes(rows, motor_only)
        await self.call(Op.AGENDA, data)
        raw = await self.call(Op.AGENDA_INFO)
        result = agenda_report(raw)
        if raw[2:13] != data or result["error"] or result["cleanup_pending"]:
            raise ProtocolError("行程未能完整核对，请重连检查")
        return result

    async def health(self):
        return health_report(await self.call(Op.HEALTH))

    async def goal(self, target=0, reserve=0):
        if (
            type(target) is not int
            or type(reserve) is not int
            or not (
                (target == 0 and reserve == 0)
                or (1704067200 <= target < 4102444800 and 10 <= reserve <= 50)
            )
        ):
            raise ValueError("请填写有效的散场时间和 10–50% 的保留电量")
        await self.call(Op.GOAL, u32(target) + bytes([reserve]))
        return await self.health()

    def seed(self, state):
        if not state.bound or state.model != self.model or state.salt == bytes(16):
            raise ValueError("设备未绑定")
        return mac(self._key, b"SEED" + state.salt)

    async def download(self):
        state = await self.info()
        raw = bytearray()
        for i in range(0, state.count, 10):
            block = await self.call(Op.READ, struct.pack("<HB", i, 10))
            if len(block) != 20 * min(10, state.count - i):
                raise ProtocolError("记录不完整，设备仍保留原记录")
            raw.extend(block)
        if crc(raw) != state.digest:
            raise ProtocolError("记录校验失败，设备仍保留原记录")
        return state, bytes(raw)

    async def sync(self, persist, *, clear=True):
        state, raw = await self.download()
        if not state.count:
            return 0
        batch = dict(
            unit=unit_id(self.seed(state)),
            generation=state.generation,
            count=state.count,
            crc=state.digest,
            data=base64.b64encode(raw).decode(),
        )
        expected = {k: batch[k] for k in ("unit", "generation", "count", "crc")}
        expected["sha256"] = hashlib.sha256(raw).hexdigest()
        if await persist(batch) != expected:
            raise ProtocolError("保存回执不符，设备保留原记录")
        if clear:
            await self.call(Op.ACK, state.snapshot)
        return state.count

    async def _send(self, op, data, notify=None):
        for at in range(0, len(data), self._max):
            block = data[at : at + self._max]
            new = at + len(block)
            if await self.call(op, block) != u32(new):
                raise ProtocolError("写入位置不匹配")
            if notify:
                notify(new, len(data))

    async def put_card(self, page, data, notify=None):
        if len(data) != 5000 or page not in (0, 1):
            raise ValueError("图片须为 200 × 200 单色点阵")
        await self.call(Op.PAPER, bytes([page]) + u32(crc(data)))
        await self._send(Op.PUT, data, notify)
        await self.call(Op.SAVE)
        if await self.get_card(page) != data:
            raise ProtocolError("回读图片与原图不一致")

    async def get_card(self, page):
        raw = bytearray()
        for at in range(0, 5000, 200):
            block = await self.call(Op.PAGE_READ, struct.pack("<BH", page, at))
            if len(block) != 200:
                raise ProtocolError("电子纸回读长度不符")
            raw.extend(block)
        return bytes(raw)

    async def update(self, model, image, notify=None):
        if (
            model != MODELS[self.model]
            or not 512 <= len(image) <= 0x61000
            or image[:4] != u32(0x96F3B83D)
        ):
            raise ValueError("请检查目标板和签名镜像格式")
        await self.call(Op.UPGRADE, struct.pack("<BII", self.model, len(image), crc(image)))
        await self._send(Op.SEND, image, notify)
        await self.call(Op.APPLY)
