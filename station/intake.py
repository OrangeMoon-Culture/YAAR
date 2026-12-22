"""Device registration, idempotent intake and joint opt-in identity resolution."""
from __future__ import annotations
import base64
import binascii
import hashlib
import struct
from client.protocol import eid, unit_id, MODELS
from .store import DAY, Error, integer, require, as_text, hexstr

HORIZON = 90 * DAY
SLOT = 1800
ZERO = bytes(6)
BLOCK = struct.Struct("<6s6sIbBBB")


def device(db, uid, unit, active=True):
    row = db.row("SELECT * FROM boards WHERE uid=? AND unit=?", uid, hexstr(unit, 24))
    require(row and (row["seed"] or not active), "这台设备未关联当前档案", 404)
    return row


def visible(db, uid):
    return bool(db.value("SELECT nearby FROM people WHERE id=?", uid))


def board_list(db, uid):
    rows = db.rows(
        "SELECT unit,model,label,operator,color,created,last_sync,last_generation FROM boards "
        "WHERE uid=? AND seed IS NOT NULL ORDER BY created,unit",
        uid,
    )
    return [dict(r) for r in rows]


def add_aliases(db, row, slots):
    if not row["seed"]:
        return
    db.many(
        "INSERT OR IGNORE INTO rotating VALUES(?,?,?)",
        ((eid(row["seed"], s * SLOT), s, row["unit"]) for s in slots),
    )


def refresh_aliases(db, uid):
    db.run("DELETE FROM rotating WHERE unit IN (SELECT unit FROM boards WHERE uid=?)", uid)
    if not visible(db, uid):
        # Stop future resolution. Existing public presentations are filtered again at read time.
        return
    slots = [s[0] for s in db.rows("SELECT slot FROM slots")]
    for row in db.rows("SELECT * FROM boards WHERE uid=? AND seed IS NOT NULL", uid):
        add_aliases(db, row, slots)
    reconcile(db)


def device_action(db, uid, cmd, body):
    if cmd == "device.bind":
        seed = bytes.fromhex(hexstr(body.get("seed"), 64))
        model = body.get("model")
        require(seed != bytes(32) and model in MODELS.values(), "型号或种子不正确")
        unit = unit_id(seed)
        previous = db.row("SELECT * FROM boards WHERE unit=?", unit)
        if previous:
            require(
                previous["uid"] == uid and previous["model"] == model and previous["seed"] == seed,
                "该设备已绑定其他档案，或原关联已失效",
                409,
            )
            return {"unit": unit}
    else:
        row = device(db, uid, body.get("unit"))
        unit = row["unit"]
    if cmd == "device.release":
        require(body.get("confirm") == "DROP", "请确认解除归属")
        db.run("DELETE FROM rotating WHERE unit=?", unit)
        db.run("DELETE FROM anchors WHERE unit=?", unit)
        db.run("UPDATE boards SET seed=NULL WHERE unit=?", unit)
        return {"ok": True}
    op = as_text(body.get("operator"), 32, 1, "展示身份")
    label = as_text(body.get("label", op), 24, 1, "设备昵称")
    color = integer(body.get("color", 0), 0, 7)
    if cmd == "device.bind":
        db.run(
            "INSERT INTO boards(unit,uid,seed,model,label,operator,color,created) VALUES(?,?,?,?,?,?,?,?)",
            unit,
            uid,
            seed,
            model,
            label,
            op,
            color,
            db.now,
        )
        if visible(db, uid):
            slots = [s[0] for s in db.rows("SELECT slot FROM slots")]
            add_aliases(db, device(db, uid, unit), slots)
            reconcile(db)
    elif cmd == "device.edit":
        db.run("UPDATE boards SET label=?,operator=?,color=? WHERE unit=?", label, op, color, unit)
    else:
        raise Error("不支持的设备操作", 404)
    return {"unit": unit}


def ensure_slots(db, needed):
    db.run("DELETE FROM slots WHERE slot<?", (db.now - HORIZON) // SLOT - 2)
    missing = set(needed) - {a[0] for a in db.rows("SELECT slot FROM slots")}
    if not missing:
        return
    db.many("INSERT INTO slots VALUES(?)", ((s,) for s in sorted(missing)))
    for row in db.rows(
        "SELECT b.unit,b.seed FROM boards b JOIN people p ON b.uid=p.id "
        "WHERE b.seed IS NOT NULL AND p.nearby=1"
    ):
        add_aliases(db, row, missing)


def decode_batch(body):
    b = body.get("batch")
    require(type(b) is dict, "缺少同步批次")
    unit = hexstr(b.get("unit"), 24)
    generation = integer(b.get("generation"), 0, 0xFFFFFFFF)
    count = integer(b.get("count"), 1, 1536)
    digest = integer(b.get("crc"), 0, 0xFFFFFFFF)
    encoded = b.get("data")
    require(type(encoded) is str and len(encoded) == 4 * ((count * BLOCK.size + 2) // 3), "记录数量与长度不符")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise Error("无法解码记录") from None
    require(len(data) == count * BLOCK.size and binascii.crc32(data) == digest, "批次校验失败，保留原始数据")
    receipt = dict(
        unit=unit,
        generation=generation,
        count=count,
        crc=digest,
        sha256=hashlib.sha256(data).hexdigest(),
    )
    return data, receipt


def check_record(entry):
    mine, peer, stamp, dbm, kind, topic, aux = entry
    require(mine != ZERO and 1 <= kind <= 6, "无效记录类型")
    if kind <= 4:
        require(peer not in (ZERO, mine) and -100 <= dbm <= 10, "雷达记录格式错误")
    else:
        require(peer == ZERO and dbm == 0 and topic == 0, "离线记录格式错误")
    if kind <= 2:
        require(topic in (0, 1, 2, 4, 8) and not aux, "话题格式错误")
    if kind == 3:
        require(not topic and not aux, "队伍记录格式错误")
    if kind == 4:
        require(topic or aux, "灯塔编号不能为空")
    if kind == 5:
        require(aux < 2, "书签页码不正确")
    if kind == 6:
        require(1 <= aux <= 180, "计时记录不正确")


def verified_stamp(db, seed, entry):
    mine, _, stamp, *_ = entry
    if not 1704067200 <= stamp <= db.now + 300:
        return 0
    return stamp if any(eid(seed, stamp + d * SLOT) == mine for d in (-1, 0, 1)) else 0


def accepted(db, event):
    """Choose one visible event per uploader/peer window, preserving the complete archive."""
    if event["kind"] > 4:
        return True
    query = "target=?" if event["target"] else "peer=?"
    args = (
        event["uid"],
        event["id"],
        event["target"] or event["peer"],
        event["received"] - 14399,
        event["received"] + 14399,
    )
    prior = db.rows(
        "SELECT id,kind FROM events WHERE uid=? AND shown=1 AND id<>? AND "
        + query
        + " AND received BETWEEN ? AND ? ORDER BY received,id",
        *args,
    )
    if not prior:
        return True
    strongest = min(prior, key=lambda r: (r["kind"] != 2, r["id"]))
    if (strongest["kind"] != 2, strongest["id"]) < (event["kind"] != 2, event["id"]):
        db.run("UPDATE events SET shown=0 WHERE id=?", event["id"])
        return False
    db.many("UPDATE events SET shown=0 WHERE id=?", [(e["id"],) for e in prior])
    return True


def resolve(db, e):
    if e["stamp"]:
        slot = e["stamp"] // SLOT
        matches = db.rows(
            "SELECT DISTINCT b.uid,b.unit FROM rotating r JOIN boards b ON b.unit=r.unit "
            "JOIN people p ON p.id=b.uid WHERE r.eid=? AND r.slot BETWEEN ? AND ? "
            "AND p.nearby=1 AND b.seed IS NOT NULL",
            e["peer"],
            slot - 1,
            slot + 1,
        )
    else:
        matches = []
    if not matches and e["kind"] in (1, 2, 3):
        # Lost clock after power loss. Only independently submitted mirror pairs can resolve.
        matches = db.rows(
            "SELECT DISTINCT x.uid,x.unit FROM events x JOIN people p ON p.id=x.uid "
            "JOIN boards b ON b.unit=x.unit WHERE x.mine=? AND x.peer=? AND x.uid<>? "
            "AND x.received>=? AND p.nearby=1 AND b.seed IS NOT NULL AND x.kind IN (1,2,3)",
            e["peer"],
            e["mine"],
            e["uid"],
            db.now - HORIZON,
        )
    if len(matches) != 1:
        return
    target, partner = matches[0]
    if target == e["uid"] or db.blocked(e["uid"], target):
        return
    if e["kind"] == 4:
        number = e["topic"] + 256 * e["aux"]
        anchor = db.row(
            "SELECT * FROM anchors WHERE number=? AND unit=? AND (until=0 OR until>=?)",
            number,
            partner,
            e["stamp"] or db.now,
        )
        if not anchor or not e["stamp"]:
            return
        db.run(
            "INSERT OR IGNORE INTO visits VALUES(?,?,?,?,?)",
            e["uid"],
            number,
            anchor["name"],
            anchor["city"],
            db.now,
        )
        db.place(e["uid"], anchor["city"], "灯塔")
    db.run("UPDATE events SET target=?,partner=? WHERE id=?", target, partner, e["id"])
    enriched = dict(e, target=target, partner=partner)
    if accepted(db, enriched) and e["shown"] and e["kind"] != 4:
        db.notify(target, "passive", e["uid"], e["id"])


def mutual(db):
    pairs = db.rows(
        """SELECT a.id first,b.id second,a.uid u,b.uid v,a.stamp t1,b.stamp t2,
                    p.touch t,q.touch s FROM events a
                    JOIN events b ON a.peer=b.mine AND a.mine=b.peer AND a.id<b.id
                    JOIN people p ON p.id=a.uid JOIN people q ON q.id=b.uid
                    WHERE a.target=b.uid AND b.target=a.uid AND a.kind=2 AND b.kind=2
                    AND a.mutual=0 AND b.mutual=0 AND p.nearby=1 AND q.nearby=1
                    AND a.received>=? AND b.received>=?""",
        db.now - HORIZON,
        db.now - HORIZON,
    )
    for row in pairs:
        a, b = row["u"], row["v"]
        if db.blocked(a, b):
            continue
        if row["t1"] and row["t2"] and abs(row["t1"] - row["t2"]) > 180:
            continue
        db.run("UPDATE events SET mutual=1 WHERE id IN (?,?)", row["first"], row["second"])
        if not all(row[k] for k in ("t", "s", "t1", "t2")) or db.friend(a, b):
            continue
        db.run(
            "INSERT INTO contacts VALUES(?,?,?,?,?) ON CONFLICT(lo,hi) DO UPDATE SET "
            "accepted=1,created=excluded.created",
            min(a, b),
            max(a, b),
            a,
            1,
            db.now,
        )
        db.notify(a, "mutual", b, row["first"])
        db.notify(b, "mutual", a, row["second"])


def reconcile(db):
    # Only the person who uploaded a record and an opted-in peer may learn this link.
    rows = db.rows(
        """SELECT e.* FROM events e JOIN people p ON e.uid=p.id
                    JOIN boards b ON b.unit=e.unit WHERE b.seed IS NOT NULL AND e.target IS NULL
                    AND p.nearby=1 AND e.kind<=4 AND e.received>=? AND
                    (EXISTS(SELECT 1 FROM rotating r WHERE r.eid=e.peer)
                    OR EXISTS(SELECT 1 FROM events x WHERE x.peer=e.mine AND x.mine=e.peer))
                    ORDER BY e.id""",
        db.now - HORIZON,
    )
    for e in rows:
        resolve(db, e)
    mutual(db)


def upload(db, uid, body):
    data, r = decode_batch(body)
    city = as_text(body.get("city", ""), 24, 0, "城市")
    unit = r["unit"]
    board = device(db, uid, unit)
    gen = r["generation"]
    if db.value("SELECT 1 FROM batches WHERE unit=? AND generation=? AND sha=?", unit, gen, r["sha256"]):
        return r
    previous = db.row(
        "SELECT raw,total FROM batches WHERE unit=? AND generation=? ORDER BY id DESC LIMIT 1", unit, gen
    )
    if previous:
        require(previous["total"] <= r["count"], "旧批次长度倒退，请先核对本机备份", 409)
    needed = set()
    additions = []
    for i, entry in enumerate(BLOCK.iter_unpack(data)):
        check_record(entry)
        mine, peer, measured, dbm, kind, topic, aux = entry
        stamp = verified_stamp(db, board["seed"], entry)
        if previous and i < previous["total"]:
            old = BLOCK.unpack_from(previous["raw"], i * BLOCK.size)
            if old == entry:
                continue
            # A failed ACK may be followed by a real upgrade from encounter to touch.
            require(old[1] == peer and old[4] in (1, 3, 4) and kind == 2, "同一批次出现不兼容的记录", 409)
            db.run(
                """UPDATE events SET mine=?,measured=?,stamp=?,db=?,kind=?,topic=?,aux=?,
                    mutual=0,shown=1,partner=NULL,target=NULL WHERE unit=? AND generation=? AND item=?""",
                mine,
                measured,
                stamp,
                dbm,
                kind,
                topic,
                aux,
                unit,
                gen,
                i,
            )
        else:
            db.run(
                """INSERT INTO events(uid,unit,generation,item,mine,peer,measured,stamp,db,kind,topic,aux,city,received)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                uid,
                unit,
                gen,
                i,
                mine,
                peer,
                measured,
                stamp,
                dbm,
                kind,
                topic,
                aux,
                city,
                db.now,
            )
        event = db.row("SELECT * FROM events WHERE unit=? AND generation=? AND item=?", unit, gen, i)
        if accepted(db, event) and kind <= 4:
            additions.append(event["id"])
        if kind <= 4 and stamp and stamp >= db.now - HORIZON:
            needed.update((stamp // SLOT + d for d in (-1, 0, 1)))
    db.run(
        "INSERT INTO batches(unit,generation,total,crc,sha,raw,received,city) VALUES(?,?,?,?,?,?,?,?)",
        unit,
        gen,
        r["count"],
        r["crc"],
        r["sha256"],
        data,
        db.now,
        city,
    )
    db.run("UPDATE boards SET last_sync=?,last_generation=? WHERE unit=?", db.now, gen, unit)
    ensure_slots(db, needed)
    reconcile(db)
    if city and any(db.value("SELECT shown FROM events WHERE id=?", item) for item in additions):
        db.place(uid, city, "上传")
    return r
