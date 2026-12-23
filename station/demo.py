"""Short-lived local demo. Uses the same SQLite ingestion and privacy rules as a normal station."""
import base64
import secrets
import time
import zlib
from client.protocol import eid, mac, unit_id
from .store import database, DAY, require
from .intake import BLOCK, ZERO, device_action, upload
from .journal import publish_anchor
from .social import find, contact

# Public test fixture shared with the browser simulator. Never accepted for real units.
DEMO_KEY = bytes(range(1, 17))
DEMO_SALT = bytes(range(16, 32))

PEOPLE = [
    ("云间", "能天使", "上海", "交换明信片，喜欢记录展馆里的灯光。", 1),
    ("蓝莓汽水", "佩丽卡", "杭州", "找我交换手绘小卡。", 3),
    ("晚潮", "莱万汀", "上海", "带了两支印章，想一起盖满本子。", 2),
    ("习风", "阿米娅", "苏州", "下午在外场拍照。", 4),
    ("茉莉", "能天使", "南京", "今天做了银色的小徽章。", 5),
    ("北门邮局", "活动灯塔", "上海", "虚构的演示签到位。", 6),
    ("止水", "银灰", "上海", "交换挂件，喜欢散步。", 0),
    ("纸鹤", "能天使", "上海", "中午一起逛摊。", 7),
    ("山茶", "陈千语", "成都", "想找人合影。", 2),
    ("回形针", "凯尔希", "杭州", "带了一沓印好的地图。", 4),
]


def install(path, now=None):
    now = int(now or time.time())
    with database(path, lambda: now) as db, db.transaction():
        ids = []
        seeds = []
        tags = []
        for i, (name, op, city, desc, color) in enumerate(PEOPLE):
            tag = secrets.token_hex(6)
            uid = db.run(
                """INSERT INTO people(tag,nickname,operator,city,intro,color,nearby,matchable,touch,created)
                          VALUES(?,?,?,?,?,?,1,?,1,?)""",
                tag,
                name,
                op,
                city,
                desc,
                color,
                int(i != 5),
                now - DAY * (12 + i),
            ).lastrowid
            tags.append(tag)
            ids.append(uid)
            db.run(
                "INSERT INTO accounts VALUES(?,?,?,?)",
                f"experience{i}",
                uid,
                secrets.token_bytes(16),
                secrets.token_bytes(32),
            )
            for day in range(9):
                db.run("INSERT INTO days VALUES(?,?)", uid, db.day - day)
            seed = mac(DEMO_KEY, b"SEED" + DEMO_SALT) if i == 0 else secrets.token_bytes(32)
            seeds.append(seed)
            device_action(
                db,
                uid,
                "device.bind",
                dict(
                    seed=seed.hex(),
                    model={2: "AK50D", 5: "EF47D"}.get(i, "AK50" if not i % 2 else "EF47"),
                    operator=op,
                    label="微光一号" if not i else name + "的通行证",
                    color=color,
                ),
            )
        device_action(
            db,
            ids[0],
            "device.bind",
            dict(
                seed=mac(DEMO_KEY, b"SEED" + DEMO_SALT[:-1] + bytes((32,))).hex(),
                model="EF47",
                operator="佩丽卡",
                label="微光二号",
                color=4,
            ),
        )
        # Keep main bench identities distinct. Must match simulator/bridge.c: 30 + model.
        for model, octet, operator, label, color in (
            ("AK50D", 33, "巡场员", "侧光三号", 3),
            ("EF47D", 34, "引导员", "侧光四号", 2),
            ("AK50E", 35, "观演者", "逐光五号", 4),
            ("EF47E", 36, "摄影师", "逐光六号", 5),
        ):
            device_action(
                db,
                ids[0],
                "device.bind",
                dict(
                    seed=mac(DEMO_KEY, b"SEED" + DEMO_SALT[:-1] + bytes((octet,))).hex(),
                    model=model,
                    operator=operator,
                    label=label,
                    color=color,
                ),
            )
        publish_anchor(db, unit_id(seeds[5]), 1008, "北门邮局", "上海", "演示场馆 · 北门大厅，虚构点位")

        def add(who, seq, items, city="上海"):
            b = bytearray()
            for other, ago, kind, topic, aux in items:
                epoch = now - ago
                b.extend(
                    BLOCK.pack(
                        eid(seeds[who], epoch),
                        eid(seeds[other], epoch) if other >= 0 else ZERO,
                        epoch,
                        -43 if kind == 2 else -62 - other if other >= 0 else 0,
                        kind,
                        topic,
                        aux,
                    )
                )
            upload(
                db,
                ids[who],
                dict(
                    city=city,
                    batch=dict(
                        unit=unit_id(seeds[who]),
                        generation=seq,
                        count=len(items),
                        crc=zlib.crc32(b),
                        data=base64.b64encode(b).decode(),
                    ),
                ),
            )

        add(0, 1, [(8, DAY * 5 + 2060, 1, 4, 0), (9, DAY * 5, 1, 0, 0)], "杭州")
        add(
            0,
            2,
            [
                (4, 11830, 1, 2, 0),
                (3, 9310, 3, 0, 0),
                (-1, 5370, 5, 0, 0),
                (5, 3760, 4, 240, 3),
                (-1, 1830, 6, 0, 25),
                (2, 1110, 1, 1, 0),
                (1, 620, 2, 8, 0),
            ],
        )
        add(1, 1, [(0, 620, 2, 8, 0)])
        add(6, 1, [(0, 189, 1, 0, 0)])
        find(db, ids[0], {})
        for i in (2, 3):
            contact(db, ids[0], dict(tag=tags[i], action="ask"))
            contact(db, ids[i], dict(tag=tags[0], action="accept"))
        contact(db, ids[0], dict(tag=tags[1], action="star", on=True))
        contact(db, ids[1], dict(tag=tags[0], action="greet"))
        contact(db, ids[2], dict(tag=tags[0], action="greet"))
        contact(db, ids[0], dict(tag=tags[2], action="greet"))
        contact(db, ids[6], dict(tag=tags[0], action="ask"))
        db.run("UPDATE notices SET seen=1 WHERE what IN ('accepted','mutual')")


def sign_in(path, body):
    require(isinstance(body, dict), "请求格式不正确")
    require(body.get("as", "owner") in ("owner", "friend"), "演示身份无效")
    name = {"owner": "experience0", "friend": "experience1"}.get(body.get("as", "owner"))
    require(name, "请选择演示身份")
    with database(path) as db, db.transaction():
        row = db.row("SELECT uid FROM accounts WHERE name=?", name)
        require(row, "演示尚未初始化")
        return db.start(name, row["uid"])


def bench(path, token):
    """Current identifiers of synthetic peers only. Never export their discovery seeds."""
    with database(path) as db, db.transaction(False):
        db.session(token)
        peers = []
        for i in (1, 2, 5):
            row = db.row(
                "SELECT seed,nickname,model FROM boards JOIN people ON people.id=boards.uid "
                "JOIN accounts ON accounts.uid=people.id WHERE name=? AND seed IS NOT NULL "
                "ORDER BY boards.created,unit LIMIT 1",
                f"experience{i}",
            )
            peers.append(
                dict(eid=eid(row["seed"], db.now).hex(), name=row["nickname"], model=row["model"])
                if row
                else None
            )
        return {"now": db.now, "peers": peers}
