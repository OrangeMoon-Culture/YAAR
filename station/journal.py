"""Privacy-filtered timelines. The raw archive and the social counter are distinct."""
import base64
from .store import DAY, ZONE, require, as_text, integer, flag
from .social import public, full_profile, network, unread
from .intake import board_list, device, reconcile

CATEGORIES = {
    "days": ("足迹", [(7, "第七日"), (30, "月相"), (100, "百日手记"), (365, "一年四季")]),
    "streak": ("足迹", [(30, "不间断的三十天")]),
    "friends": ("好友", [(1, "第一封回信"), (10, "十人小队"), (50, "长长的通讯录"), (100, "满场朋友")]),
    "places": ("城市", [(1, "第一站"), (3, "周末远行"), (5, "辗转五城"), (10, "南来北往")]),
    "scans": ("雷达", [(1, "初遇"), (50, "五十次擦肩"), (500, "人海")]),
    "peak": ("雷达", [(100, "百人会场")]),
    "mutual": ("交流", [(1, "双向确认"), (10, "心照不宣")]),
    "marks": ("手记", [(1, "此刻值得留下"), (10, "书签收藏家")]),
    "resonance": ("交流", [(1, "早安，晚安"), (7, "七次回应")]),
    "visits": ("灯塔", [(1, "循光而至"), (3, "三处灯塔")]),
}


def stats(db, uid):
    one = db.value
    days = [r[0] for r in db.rows("SELECT day FROM days WHERE uid=? ORDER BY day DESC", uid)]
    streak = 0
    while streak < len(days) and days[streak] == db.day - streak:
        streak += 1
    groups = db.rows(
        "SELECT (received+?)/? day,count(*) records FROM events WHERE uid=? AND shown=1 AND kind<=4 GROUP BY day",
        ZONE,
        DAY,
        uid,
    )
    start = db.day * DAY - ZONE
    return dict(
        days=len(days),
        streak=streak,
        friends=one("SELECT count(*) FROM contacts WHERE (lo=? OR hi=?) AND accepted=1", uid, uid),
        places=one("SELECT count(*) FROM places WHERE uid=?", uid),
        scans=sum(r["records"] for r in groups),
        peak=max((r["records"] for r in groups), default=0),
        today=sum(r["records"] for r in groups if r["day"] == db.day),
        marks=one("SELECT count(*) FROM events WHERE uid=? AND kind=5", uid),
        mutual=one("SELECT count(*) FROM events WHERE uid=? AND kind=2 AND mutual=1 AND shown=1", uid),
        resonance=one(
            """SELECT count(*) FROM greetings a JOIN greetings b
                         ON a.uid=b.other AND a.other=b.uid AND a.day=b.day WHERE a.uid=?""",
            uid,
        ),
        visits=one("SELECT count(*) FROM visits WHERE uid=?", uid),
        active=one("SELECT count(*) FROM boards WHERE uid=? AND seed IS NOT NULL", uid),
        archived=one("SELECT count(*) FROM events WHERE uid=?", uid),
        passive=one(
            """SELECT count(*) FROM events e JOIN people p ON e.uid=p.id
                       WHERE e.target=? AND e.shown=1 AND e.kind<>4 AND p.nearby=1 AND NOT EXISTS(
                       SELECT 1 FROM blocks b WHERE (b.uid=e.uid AND b.other=?) OR (b.other=e.uid AND b.uid=?))""",
            uid,
            uid,
            uid,
        )
        if db.person(uid)["nearby"]
        else 0,
        received_today=one("SELECT count(*) FROM greetings WHERE uid=? AND stamp>=?", uid, start),
    )


def awards(db, uid, counters):
    previous = {r["code"]: r["stamp"] for r in db.rows("SELECT * FROM honours WHERE uid=?", uid)}
    result = []
    for key, (label, tiers) in CATEGORIES.items():
        for level, (value, name) in enumerate(tiers):
            code = f"{key}-{value}"
            progress = counters[key]
            if code not in previous and progress >= value:
                db.run("INSERT OR IGNORE INTO honours VALUES(?,?,?)", uid, code, db.now)
                previous[code] = db.now
            result.append(
                dict(
                    code=code,
                    title=name,
                    group=label,
                    target=value,
                    metric=key,
                    progress=progress,
                    grade=level,
                    earned=previous.get(code),
                )
            )
    return result


def anchors(db):
    items = []
    f = """SELECT a.number,a.city,a.address,a.name,a.until FROM anchors a JOIN boards b ON b.unit=a.unit
         JOIN people p ON p.id=b.uid WHERE p.nearby=1 AND b.seed IS NOT NULL
         AND (a.until=0 OR a.until>?) ORDER BY a.city,a.number"""
    for r in db.rows(f, db.now):
        items.append(dict(r))
    return items


def publish_anchor(db, unit, number, name, city, address, until=0):
    """Administrator-only local operation. Never exposed as an HTTP route."""
    row = db.row("SELECT * FROM boards WHERE unit=? AND seed IS NOT NULL", unit)
    require(row and db.person(row["uid"])["nearby"], "灯塔设备须完成绑定且开启互认")
    integer(number, 1, 65535)
    integer(until, 0, 4102444799)
    require(not until or until > db.now, "结束时间应晚于当前时间")
    prior = db.row("SELECT * FROM anchors WHERE number=? OR unit=?", number, unit)
    require(not prior or (prior["unit"] == unit and prior["number"] == number), "编号已占用或该设备已有编号", 409)
    db.run(
        """INSERT INTO anchors VALUES(?,?,?,?,?,?) ON CONFLICT(number) DO UPDATE SET
             name=excluded.name,city=excluded.city,address=excluded.address,until=excluded.until""",
        number,
        unit,
        as_text(name, 48, 1, "名称"),
        as_text(city, 24, 1, "城市"),
        as_text(address, 96, 1, "地址"),
        until,
    )
    reconcile(db)


def timeline(db, uid, body):
    before = integer(body.get("before", 2**63 - 1), 1, 2**63 - 1)
    limit = integer(body.get("limit", 40), 1, 100)
    start = integer(body.get("start", 0), 0, 4102444799)
    end = integer(body.get("end", 4102444800), 1, 4102444800)
    require(end > start, "日期范围不正确")
    scope = body.get("scope", "all")
    require(scope in ("all", "own", "passive", "touch", "marks", "favorite", "anchors"), "找不到筛选条件")
    mine = db.person(uid)
    test = {
        "own": "e.uid=:u",
        "passive": "e.target=:u",
        "touch": "e.kind=2",
        "marks": "e.kind IN (5,6)",
        "favorite": "n.favorite=1",
        "anchors": "e.kind=4",
        "all": "1",
    }[scope]
    if scope in ("all", "touch"):
        # A two-sided encounter appears once. The passive view still shows its other direction.
        test += """ AND (e.uid=:u OR NOT EXISTS(SELECT 1 FROM events m
            WHERE m.uid=:u AND m.target=e.uid AND m.shown=1 AND m.mine=e.peer AND m.peer=e.mine
            AND m.received BETWEEN e.received-14399 AND e.received+14399))"""
    sql = (
        """SELECT e.*,n.body,n.favorite,b.operator,b.label FROM events e
           LEFT JOIN notes n ON n.event=e.id AND n.uid=:u
           JOIN boards b ON b.unit=e.unit JOIN people p ON p.id=e.uid
           WHERE (e.uid=:u OR (e.target=:u AND :active=1 AND p.nearby=1 AND e.kind<>4 AND
                   NOT EXISTS(SELECT 1 FROM blocks v WHERE (v.uid=:u AND v.other=e.uid)
                               OR (v.uid=e.uid AND v.other=:u))))
           AND e.shown=1 AND e.id<:before
           AND (CASE WHEN e.uid=:u THEN COALESCE(e.stamp,0)
                 ELSE (COALESCE(e.stamp,0)/900)*900 END) BETWEEN :start AND :last AND ("""
        + test
        + """) ORDER BY e.id DESC LIMIT :n"""
    )
    rows = db.db.execute(
        sql, dict(u=uid, active=mine["nearby"], n=limit + 1, before=before, start=start, last=end - 1)
    ).fetchall()
    results = []
    for row in rows[:limit]:
        own = row["uid"] == uid
        person = None
        if row["kind"] <= 3:
            person = public(db, uid, row["target"] if own else row["uid"], nearby=True)
            if person:
                partner = row["partner"] if own else row["unit"]
                identity = db.row(
                    "SELECT operator,label,color FROM boards WHERE unit=? AND seed IS NOT NULL", partner
                )
                if identity:
                    person.update(identity)
        item = dict(
            id=row["id"],
            kind=row["kind"],
            stamp=row["stamp"] or None,
            own=own,
            mutual=bool(row["mutual"] and person),
            peer=person,
            topic=row["topic"] if row["kind"] <= 2 else 0,
            favorite=bool(row["favorite"]),
            note=row["body"] or "",
        )
        if own:
            item.update(
                received=row["received"],
                city=row["city"],
                rssi=row["db"] if row["kind"] <= 4 else None,
                operator=row["operator"],
                device=row["label"],
                aux=row["aux"],
            )
            if row["kind"] == 4:
                number = row["topic"] + 256 * row["aux"]
                item.update(
                    anchor=number,
                    validated=bool(row["target"]),
                    title=db.value("SELECT name FROM visits WHERE uid=? AND number=?", uid, number)
                    if row["target"]
                    else "",
                )
        elif item["stamp"]:
            item["stamp"] = item["stamp"] // 900 * 900
        results.append(item)
    return {"items": results, "before": results[-1]["id"] if len(rows) > limit else None}


def edit_note(db, uid, data):
    event = integer(data.get("id"), 1, 2**63 - 2)
    rows = timeline(db, uid, {"limit": 1, "before": event + 1})["items"]
    require(rows and rows[0]["id"] == event, "无法查看这条记录", 404)
    text = as_text(data.get("note", ""), 200, 0, "私人备注")
    star = flag(data.get("favorite", False))
    db.run(
        """INSERT INTO notes VALUES(?,?,?,?) ON CONFLICT(uid,event)
              DO UPDATE SET body=excluded.body,favorite=excluded.favorite""",
        uid,
        event,
        text,
        star,
    )
    return {"ok": True}


def home(db, uid, account):
    counters = stats(db, uid)
    personal = dict(
        me=full_profile(db.person(uid)),
        account=account,
        accounts=[r[0] for r in db.rows("SELECT name FROM accounts WHERE uid=? ORDER BY name", uid)],
        devices=board_list(db, uid),
        stats=counters,
        awards=awards(db, uid, counters),
        timeline=timeline(db, uid, {}),
        network=network(db, uid),
        notifications=unread(db, uid),
        footprints=[
            dict(r)
            for r in db.rows("SELECT city,stamp,source FROM places WHERE uid=? ORDER BY stamp DESC", uid)
        ],
        visits=[
            dict(r)
            for r in db.rows(
                "SELECT number,name,city,stamp FROM visits WHERE uid=? ORDER BY stamp DESC", uid
            )
        ],
        anchors=anchors(db),
        now=db.now,
    )
    return personal


def export_batch(db, uid, data):
    unit = data.get("unit")
    device(db, uid, unit, False)
    gen = integer(data.get("generation"), 0, 0xFFFFFFFF)
    batch = db.row(
        "SELECT * FROM batches WHERE unit=? AND generation=? ORDER BY id DESC LIMIT 1", unit, gen
    )
    require(batch, "未找到这个批次", 404)
    return dict(
        unit=unit,
        generation=gen,
        count=batch["total"],
        crc=batch["crc"],
        data=base64.b64encode(batch["raw"]).decode(),
    )


def batches(db, uid):
    rows = db.rows(
        """SELECT q.unit,q.generation,q.total,q.crc,q.sha,q.city,q.received,b.label FROM
                  batches q JOIN boards b ON b.unit=q.unit JOIN
                  (SELECT max(id) x FROM batches GROUP BY unit,generation) t ON t.x=q.id
                  WHERE b.uid=? ORDER BY q.id DESC""",
        uid,
    )
    return [dict(row) for row in rows]
