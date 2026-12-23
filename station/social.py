"""Profile disclosure, deliberate online matches, contact requests and daily greetings."""
from .store import Error, require, integer, flag, as_text
from .intake import refresh_aliases
from .exchange import shared, separate

PUBLIC = ("tag", "nickname", "intro", "operator", "color")
GAME = ("game_id", "game_uid", "server")
FLAGS = ("nearby", "matchable", "touch", "share_game")
TEXT = {
    "nickname": 24,
    "intro": 96,
    "operator": 32,
    "city": 24,
    "game_id": 32,
    "game_uid": 32,
    "server": 20,
}


def full_profile(row):
    obj = {k: row[k] for k in ("tag", "color", "created", *TEXT)}
    obj.update({k: bool(row[k]) for k in FLAGS})
    return obj


def update_profile(db, uid, data):
    old = db.person(uid)
    values = {
        k: as_text(data.get(k, old[k]), n, 1 if k == "nickname" else 0, k) for k, n in TEXT.items()
    }
    values["color"] = integer(data.get("color", old["color"]), 0, 7)
    for k in FLAGS:
        values[k] = flag(data.get(k, bool(old[k])))
    require(not values["touch"] or values["nearby"], "自动加好友需要先开启线下互认")
    require(not values["matchable"] or values["operator"] or values["city"], "请至少填一个展示身份或城市")
    db.run(
        "UPDATE people SET " + ",".join(k + "=?" for k in values) + " WHERE id=?", *values.values(), uid
    )
    if old["nearby"] != values["nearby"]:
        refresh_aliases(db, uid)
    return full_profile(db.person(uid))


def public(db, viewer, other, *, nearby=False):
    if not other or db.blocked(viewer, other):
        return None
    row = db.person(other)
    if nearby and (not row["nearby"] or not db.person(viewer)["nearby"]):
        return None
    info = {k: row[k] for k in PUBLIC}
    if db.friend(viewer, other) and row["share_game"]:
        info.update({k: row[k] for k in GAME})
    return info


def profile_card(db, viewer, other):
    card = public(db, viewer, other)
    require(card, "档案不可见", 404)
    known = db.friend(viewer, other)
    edge = db.row("SELECT * FROM contacts WHERE lo=? AND hi=?", min(viewer, other), max(viewer, other))
    event = db.value(
        "SELECT 1 FROM events WHERE (uid=? AND target=?) OR (uid=? AND target=?)",
        viewer,
        other,
        other,
        viewer,
    )
    encounter = bool(event and public(db, viewer, other, nearby=True))
    matched = db.value("SELECT 1 FROM meetings WHERE uid=? AND other=?", viewer, other)
    require(
        known or edge or encounter or (matched and db.person(other)["matchable"])
        or shared(db, viewer, other),
        "档案不可见", 404,
    )
    card.update(
        relationship="friend"
        if known
        else "none"
        if not edge
        else "sent"
        if edge["asker"] == viewer
        else "received"
    )
    return card


def find(db, uid, data):
    mine = db.person(uid)
    require(mine["matchable"], "先在个人档案中开启公开寻访")
    option = data.get("filter", "all")
    require(option in ("all", "city", "operator", "both"), "筛选方式不对")
    require(option not in ("city", "both") or mine["city"], "请填写自选城市")
    require(option not in ("operator", "both") or mine["operator"], "请填写展示身份")
    rows = db.rows(
        """SELECT p.* FROM people p WHERE p.id<>? AND p.matchable=1 AND
            ((p.city<>'' AND p.city=?) OR (p.operator<>'' AND p.operator=? COLLATE NOCASE))
            AND NOT EXISTS(SELECT 1 FROM blocks b WHERE (b.uid=? AND b.other=p.id) OR (b.other=? AND b.uid=p.id))
            AND NOT EXISTS(SELECT 1 FROM contacts c WHERE c.lo=min(p.id,?) AND c.hi=max(p.id,?) AND accepted=1)
            ORDER BY (p.operator=? COLLATE NOCASE AND p.city=?) DESC,p.created DESC,p.id""",
        uid,
        mine["city"],
        mine["operator"],
        uid,
        uid,
        uid,
        uid,
        mine["operator"],
        mine["city"],
    )
    found = []
    for p in rows:
        region = bool(mine["city"] and p["city"] == mine["city"])
        fandom = bool(mine["operator"] and p["operator"].casefold() == mine["operator"].casefold())
        if option in ("both", "city") and not region:
            continue
        if option in ("both", "operator") and not fandom:
            continue
        other = p["id"]
        db.run(
            """INSERT INTO meetings VALUES(?,?,?,?,?) ON CONFLICT(uid,other)
                 DO UPDATE SET region=excluded.region,fandom=excluded.fandom,stamp=excluded.stamp""",
            uid,
            other,
            int(region),
            int(fandom),
            db.now,
        )
        item = profile_card(db, uid, other)
        item.update(city_match=region, operator_match=fandom, stamp=db.now)
        found.append(item)
        if len(found) >= 50:
            break
    if found and mine["city"]:
        db.place(uid, mine["city"], "寻访")
    return {"people": found}


def contact(db, uid, data):
    action = data.get("action")
    other = db.tag_id(data.get("tag"), uid, action in ("block", "unblock"))
    a, b = sorted((uid, other))
    edge = db.row("SELECT * FROM contacts WHERE lo=? AND hi=?", a, b)
    if action == "unblock":
        db.run("DELETE FROM blocks WHERE uid=? AND other=?", uid, other)
        return {"ok": True}
    if action == "block":
        db.run("INSERT OR IGNORE INTO blocks VALUES(?,?)", uid, other)
        db.run(
            "DELETE FROM meetings WHERE (uid=? AND other=?) OR (uid=? AND other=?)",
            uid,
            other,
            other,
            uid,
        )
        db.run(
            "DELETE FROM notices WHERE (uid=? AND other=?) OR (uid=? AND other=?)",
            uid,
            other,
            other,
            uid,
        )
    if action in ("remove", "block", "reject", "withdraw"):
        if action == "reject":
            require(edge and not edge["accepted"] and edge["asker"] == other, "没有这条收到的申请", 409)
        if action == "withdraw":
            require(edge and not edge["accepted"] and edge["asker"] == uid, "没有这条发出的申请", 409)
        if action == "remove":
            require(edge and edge["accepted"], "双方并非好友", 409)
        separate(db, uid, other)
        db.run("DELETE FROM contacts WHERE lo=? AND hi=?", a, b)
        db.run("DELETE FROM stars WHERE (uid=? AND other=?) OR (uid=? AND other=?)", a, b, b, a)
        db.run(
            "DELETE FROM notices WHERE what=? AND ((uid=? AND other=?) OR (uid=? AND other=?))",
            "request",
            a,
            b,
            b,
            a,
        )
        return {"ok": True}
    if action == "ask":
        profile_card(db, uid, other)
        if edge:
            if edge["accepted"] or edge["asker"] == uid:
                return {"ok": True}
            action = "accept"
        else:
            db.run("INSERT INTO contacts VALUES(?,?,?,0,?)", a, b, uid, db.now)
            db.notify(other, "request", uid)
            return {"ok": True}
    if action == "accept":
        require(edge and edge["asker"] == other and not edge["accepted"], "没有可接受的申请", 409)
        db.run("UPDATE contacts SET accepted=1,created=? WHERE lo=? AND hi=?", db.now, a, b)
        db.notify(other, "accepted", uid)
        db.run("UPDATE notices SET seen=1 WHERE uid=? AND other=? AND what='request'", uid, other)
        return {"ok": True}
    require(edge and edge["accepted"], "只有好友可以操作", 403)
    if action == "star":
        if flag(data.get("on")):
            db.run("INSERT OR IGNORE INTO stars VALUES(?,?)", uid, other)
        else:
            db.run("DELETE FROM stars WHERE uid=? AND other=?", uid, other)
        return {"ok": True}
    if action == "greet":
        written = db.run(
            "INSERT OR IGNORE INTO greetings VALUES(?,?,?,?)", uid, other, db.day, db.now
        ).rowcount
        reciprocal = db.value(
            "SELECT 1 FROM greetings WHERE uid=? AND other=? AND day=?", other, uid, db.day
        )
        if written:
            db.notify(other, "resonance" if reciprocal else "greet", uid)
        return {"ok": True, "mutual": bool(reciprocal), "new": bool(written)}
    raise Error("未知好友操作")


def network(db, uid):
    contacts = db.rows(
        """SELECT *,CASE WHEN lo=? THEN hi ELSE lo END other
                         FROM contacts WHERE lo=? OR hi=? ORDER BY created DESC""",
        uid,
        uid,
        uid,
    )
    result = {name: [] for name in ("friends", "received", "sent", "matched", "blocked")}
    for row in contacts:
        other = row["other"]
        card = public(db, uid, other)
        if not card:
            continue
        card["stamp"] = row["created"]
        if not row["accepted"]:
            result["sent" if row["asker"] == uid else "received"].append(card)
            continue
        card["star"] = bool(db.value("SELECT 1 FROM stars WHERE uid=? AND other=?", uid, other))
        card["given"] = bool(
            db.value("SELECT 1 FROM greetings WHERE uid=? AND other=? AND day=?", uid, other, db.day)
        )
        card["got"] = bool(
            db.value("SELECT 1 FROM greetings WHERE uid=? AND other=? AND day=?", other, uid, db.day)
        )
        result["friends"].append(card)
    result["friends"].sort(key=lambda p: (not p["star"], -p["stamp"], p["tag"]))
    for row in db.rows(
        "SELECT m.* FROM meetings m JOIN people p ON m.other=p.id WHERE m.uid=? AND p.matchable=1 "
        "ORDER BY m.stamp DESC LIMIT 50",
        uid,
    ):
        if db.friend(uid, row["other"]):
            continue
        item = profile_card(db, uid, row["other"])
        item.update(
            stamp=row["stamp"], city_match=bool(row["region"]), operator_match=bool(row["fandom"])
        )
        result["matched"].append(item)
    for row in db.rows(
        "SELECT p.tag,p.nickname FROM people p JOIN blocks b ON b.other=p.id WHERE b.uid=?", uid
    ):
        result["blocked"].append(dict(row))
    return result


def unread(db, uid):
    items = []
    for row in db.rows(
        """SELECT n.* FROM notices n LEFT JOIN events e ON n.event=e.id
                    WHERE n.uid=? AND n.seen=0 AND (n.event IS NULL OR e.shown=1)
                    ORDER BY n.id DESC LIMIT 100""",
        uid,
    ):
        peer = public(db, uid, row["other"], nearby=(row["what"] == "passive"))
        if row["other"] and not peer:
            continue
        items.append(
            dict(id=row["id"], what=row["what"], event=row["event"], peer=peer, stamp=row["stamp"])
        )
    return items
