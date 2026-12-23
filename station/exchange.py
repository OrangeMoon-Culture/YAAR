"""Two independent opt-ins for a visual card exchange. No event or friendship is minted."""
from hashlib import sha256
import secrets
import zlib
from .store import Error, require, hexstr, integer

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
TTL = 48 * 3600
LIMIT = 128


def symbols(n):
    return "".join(secrets.choice(ALPHABET) for _ in range(n))


def check_pair(prefix):
    # Transcription guard only, never accepted as authentication.
    word = zlib.crc32(prefix.encode("ascii"))
    return ALPHABET[(word >> 5) & 31] + ALPHABET[word & 31]


def expiry_minute(code):
    value = 0
    for char in code[7:13]:
        value = value * 32 + ALPHABET.index(char)
    return value * 60


def new_code(mark, expires):
    # This is a public, non-authorising rendezvous ID. Record the final
    # UTC minute to flag stale e-paper offline. Enforce exact time in SQLite.
    minute = expires // 60
    until = "".join(ALPHABET[(minute >> shift) & 31] for shift in range(25, -1, -5))
    payload = "YR1" + mark + until + symbols(20)
    return payload + check_pair(payload)


def parse_code(text):
    require(
        type(text) is str
        and len(text) == 35
        and text.startswith("YR1")
        and all(c in ALPHABET for c in text)
        and text[-2:] == check_pair(text[:-2]),
        "请核对见面码和末尾两位校验",
    )
    return text


def fingerprint(code):
    return sha256(code.encode("ascii")).digest()


# The same visibility condition gates the summary, the profile and a subsequent
# request for friendship. Neither observer can reveal a profile with only one scan.
MUTUAL = """FROM exchange_cards mine
    JOIN exchange_offers send ON send.uid=mine.uid AND send.allowed=1
    JOIN exchange_cards peer ON peer.fingerprint=send.target
    JOIN exchange_offers back ON back.uid=peer.uid AND back.target=mine.fingerprint AND back.allowed=1
    WHERE mine.uid=? AND mine.issued<=? AND mine.expires>? AND peer.issued<=? AND peer.expires>?
    AND NOT EXISTS (SELECT 1 FROM blocks b WHERE (b.uid=mine.uid AND b.other=peer.uid)
                 OR (b.uid=peer.uid AND b.other=mine.uid))"""


def query(db, uid):
    return (uid, db.now, db.now, db.now, db.now)


def shared(db, uid, other):
    return bool(db.value("SELECT 1 " + MUTUAL + " AND peer.uid=?", *query(db, uid), other))


def separate(db, a, b):
    # Never turn a block into a lookup oracle for someone who photographed
    # a code. A one-sided offer remains opaque and inert until withdrawn.
    rows = []
    for uid, peer in ((a, b), (b, a)):
        ref = db.value(
            """SELECT ref FROM exchange_offers WHERE uid=? AND allowed=1
               AND target=(SELECT fingerprint FROM exchange_cards WHERE uid=?)""",
            uid,
            peer,
        )
        if ref:
            rows.append((uid, ref))
    for uid, ref in rows:
        if len(rows) == 2:
            db.run("DELETE FROM exchange_offers WHERE ref=?", ref)
            db.run("UPDATE exchange_cards SET revision=revision+1 WHERE uid=?", uid)
        else:
            db.run("UPDATE exchange_offers SET allowed=0 WHERE ref=?", ref)


def current(db, uid):
    return db.row(
        "SELECT * FROM exchange_cards WHERE uid=? AND issued<=? AND expires>?", uid, db.now, db.now
    )


def view(db, uid):
    mine = current(db, uid)
    if not mine:
        return {"now": db.now, "card": None, "offers": []}
    lookup = {
        row["ref"]: row["uid"]
        for row in db.rows("SELECT send.ref,peer.uid " + MUTUAL, *query(db, uid))
    }
    items = []
    for row in db.rows(
        "SELECT ref,tail,stamp FROM exchange_offers WHERE uid=? ORDER BY stamp DESC,ref", uid
    ):
        other = lookup.get(row["ref"])
        item = {**dict(row), "peer": None}
        if other:
            record = db.person(other)
            item["peer"] = {key: record[key] for key in ("tag", "nickname", "operator", "color")}
        items.append(item)
    return {
        "now": db.now,
        "card": {k: mine[k] for k in ("code", "issued", "expires", "revision")},
        "offers": items,
    }


def issue(db, uid):
    previous = db.row("SELECT * FROM exchange_cards WHERE uid=?", uid)
    if previous:
        require(previous["issued"] <= db.now < previous["expires"], "请核对站点时钟", 409)
        return
    db.run("INSERT OR IGNORE INTO exchange_site(id,mark) VALUES(1,?)", symbols(4))
    mark = db.value("SELECT mark FROM exchange_site WHERE id=1")
    code = new_code(mark, db.now + TTL)
    db.run(
        "INSERT INTO exchange_cards(uid,code,fingerprint,issued,expires) VALUES(?,?,?,?,?)",
        uid,
        code,
        fingerprint(code),
        db.now,
        db.now + TTL,
    )


def offer(db, uid, mine, body):
    code = parse_code(body.get("peer"))
    require(code != mine["code"], "不能和自己交换")
    require(code[3:7] == mine["code"][3:7], "请使用同一站点的见面码")
    require(db.now - 60 < expiry_minute(code) <= db.now + TTL, "见面码已过期或时间异常")
    target = fingerprint(code)
    if db.value("SELECT 1 FROM exchange_offers WHERE uid=? AND target=?", uid, target):
        return
    require(
        db.value("SELECT count(*) FROM exchange_offers WHERE uid=?", uid) < LIMIT,
        "本轮已存满，请先撤回不再需要的递卡",
        409,
    )
    other = db.value(
        "SELECT uid FROM exchange_cards WHERE fingerprint=? AND issued<=? AND expires>?",
        target,
        db.now,
        db.now,
    )
    allowed = bool(other and not db.blocked(uid, other))
    db.run(
        "INSERT INTO exchange_offers(ref,uid,target,tail,stamp,allowed) VALUES(?,?,?,?,?,?)",
        secrets.token_hex(12),
        uid,
        target,
        code[-5:],
        db.now,
        int(allowed),
    )
    db.run("UPDATE exchange_cards SET revision=revision+1 WHERE uid=?", uid)


def handle(db, uid, action, body):
    # A login in another tab can change the browser cookie under a stale UI.
    if "actor" in body:
        require(body["actor"] == db.person(uid)["tag"], "登录档案已改变，请重新打开站点", 409)
        body = {k: v for k, v in body.items() if k != "actor"}
    if action == "exchange.status":
        require(not body, "查询无需参数")
    elif action == "exchange.issue":
        require(not body, "领码无需参数")
        issue(db, uid)
    elif action in ("exchange.offer", "exchange.withdraw", "exchange.revoke"):
        fields = {"own", "revision"} | {
            "exchange.offer": {"peer"},
            "exchange.withdraw": {"ref"},
            "exchange.revoke": set(),
        }[action]
        require(set(body) == fields, "请核对见面码操作")
        mine = current(db, uid)
        require(
            mine
            and body["own"] == mine["code"]
            and integer(body["revision"], 0, 2**53 - 1) == mine["revision"],
            "本轮状态已变化，请刷新并重新核对",
            409,
        )
        if action == "exchange.revoke":
            db.run("DELETE FROM exchange_cards WHERE uid=?", uid)
        elif action == "exchange.withdraw":
            ref = hexstr(body["ref"], 24)
            require(
                db.run("DELETE FROM exchange_offers WHERE uid=? AND ref=?", uid, ref).rowcount,
                "此条已撤回，请刷新",
                409,
            )
            db.run("UPDATE exchange_cards SET revision=revision+1 WHERE uid=?", uid)
        else:
            offer(db, uid, mine, body)
    else:
        raise Error("未知递卡操作", 404)
    return view(db, uid)
