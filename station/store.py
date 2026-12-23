"""Persistence and identity. All mutable commands run in a local SQLite transaction."""
from __future__ import annotations
from contextlib import contextmanager
from pathlib import Path
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
import unicodedata

DAY = 86400
ZONE = 8 * 3600
HASH_SLOTS = threading.BoundedSemaphore(3)


class Error(Exception):
    def __init__(self, message, status=400):
        self.status = status
        super().__init__(message)


def require(value, reason="输入格式不正确", status=400):
    if not value:
        raise Error(reason, status)


def as_text(value, limit=32, minimum=0, title="内容"):
    require(isinstance(value, str))
    s = unicodedata.normalize("NFC", value.strip())
    require(
        minimum <= len(s) <= limit and all(unicodedata.category(c) not in ("Cc", "Cs", "Cf") for c in s),
        f"{title}需为 {minimum} 至 {limit} 个可见字符",
    )
    return s


def integer(value, lo, hi):
    require(type(value) is int and lo <= value <= hi, f"需要 {lo} 至 {hi} 范围内的整数")
    return value


def flag(value):
    require(type(value) is bool, "选项必须为布尔值")
    return int(value)


def hexstr(value, n):
    require(isinstance(value, str) and len(value) == n and re.fullmatch("[a-f0-9]+", value), "标识格式错误")
    return value


def account(value):
    name = as_text(value, 32, 3, "登录名").lower()
    require(re.fullmatch(r"[a-z0-9_][a-z0-9_.-]{2,31}", name), "登录名使用英文、数字、点、横线或下划线")
    return name


def password(value, salt):
    require(isinstance(value, str) and 10 <= len(value) <= 128, "密码长度需为 10 至 128 个字符")
    with HASH_SLOTS:
        return hashlib.scrypt(
            value.encode("utf8"), salt=salt, n=32768, r=8, p=2, maxmem=128 * 1024**2, dklen=32
        )


def token_hash(token):
    require(isinstance(token, str) and 20 <= len(token) <= 160, "请重新登录", 401)
    return hashlib.sha256(token.encode("utf8")).digest()


def connect(path):
    db = sqlite3.connect(path, timeout=20, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("PRAGMA busy_timeout=20000")
    return db


def initialize(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = connect(path)
    try:
        require(db.execute("PRAGMA user_version").fetchone()[0] in (0, 1), "数据库版本不受支持", 500)
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(Path(__file__).with_name("schema.sql").read_text("utf8"))
    finally:
        db.close()
    return path


@contextmanager
def database(path, clock=time.time):
    db = connect(path)
    try:
        yield Store(db, int(clock()))
    finally:
        db.close()


class Store:
    def __init__(self, db, now):
        self.db = db
        self.now = now
        self.day = (now + ZONE) // DAY

    def run(self, query, *args):
        return self.db.execute(query, args)

    def many(self, query, rows):
        return self.db.executemany(query, rows)

    def row(self, query, *args):
        return self.run(query, *args).fetchone()

    def rows(self, query, *args):
        return self.run(query, *args).fetchall()

    def value(self, query, *args):
        one = self.row(query, *args)
        return one[0] if one else None

    @contextmanager
    def transaction(self, write=True):
        self.db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def notify(self, uid, what, other=None, event=None):
        self.run(
            "INSERT INTO notices(uid,what,other,event,stamp) VALUES(?,?,?,?,?)",
            uid,
            what,
            other,
            event,
            self.now,
        )

    def blocked(self, a, b):
        return self.value(
            "SELECT 1 FROM blocks WHERE (uid=? AND other=?) OR (uid=? AND other=?)", a, b, b, a
        )

    def friend(self, a, b):
        return self.value("SELECT accepted FROM contacts WHERE lo=? AND hi=?", min(a, b), max(a, b)) == 1

    def person(self, uid):
        row = self.row("SELECT * FROM people WHERE id=?", uid)
        require(row, "档案已不存在", 404)
        return row

    def tag_id(self, tag, viewer, allow_blocked=False):
        tag = hexstr(tag, 12)
        uid = self.value("SELECT id FROM people WHERE tag=?", tag)
        require(
            uid and uid != viewer and (allow_blocked or not self.blocked(viewer, uid)), "无法查看这份档案", 404
        )
        return uid

    def place(self, uid, city, source):
        if city:
            self.run("INSERT OR IGNORE INTO places VALUES(?,?,?,?)", uid, city, self.now, source)

    def session(self, token):
        digest = token_hash(token)
        row = self.row("SELECT uid,account FROM sessions WHERE digest=? AND expires>?", digest, self.now)
        require(row, "登录已过期，请重新登录", 401)
        return row

    def visit_day(self, uid):
        # Also retire public pass codes after their two-day exchange window.
        self.run("DELETE FROM exchange_cards WHERE expires<=?", self.now)
        self.run("INSERT OR IGNORE INTO days VALUES(?,?)", uid, self.day)

    def start(self, name, uid):
        token = secrets.token_urlsafe(32)
        self.run("DELETE FROM sessions WHERE expires<=?", self.now)
        self.run(
            "INSERT INTO sessions VALUES(?,?,?,?)", token_hash(token), uid, name, self.now + DAY * 30
        )
        self.visit_day(uid)
        return token

    def create(self, body):
        name = account(body.get("account"))
        nick = as_text(body.get("nickname"), 24, 1, "昵称")
        salt = secrets.token_bytes(16)
        proof = password(body.get("password"), salt)
        with self.transaction():
            require(not self.row("SELECT 1 FROM accounts WHERE name=?", name), "登录名已使用", 409)
            tag = secrets.token_hex(6)
            uid = self.run(
                "INSERT INTO people(tag,nickname,created) VALUES(?,?,?)", tag, nick, self.now
            ).lastrowid
            self.run("INSERT INTO accounts VALUES(?,?,?,?)", name, uid, salt, proof)
            return self.start(name, uid)

    def credentials(self, name, pw):
        row = self.row("SELECT * FROM accounts WHERE name=?", name)
        test = password(pw, row["salt"] if row else bytes(16))
        require(row and hmac.compare_digest(test, row["proof"]), "登录名或密码错误", 401)
        return row

    def login(self, body):
        name = account(body.get("account"))
        row = self.credentials(name, body.get("password"))
        with self.transaction():
            require(
                self.value("SELECT proof FROM accounts WHERE name=?", name) == row["proof"], "凭据已改变", 401
            )
            return self.start(name, row["uid"])

    def change_account(self, token, command, body):
        user = self.session(token)
        uid, current = user["uid"], user["account"]
        old = self.credentials(current, body.get("password"))
        if command in ("account.add", "account.password"):
            salt = secrets.token_bytes(16)
            proof = password(body.get("new_password"), salt)
        with self.transaction():
            require(
                self.session(token)["uid"] == uid
                and self.value("SELECT proof FROM accounts WHERE name=?", current) == old["proof"],
                "请重新登录",
                401,
            )
            if command == "account.add":
                name = account(body.get("account"))
                require(not self.row("SELECT 1 FROM accounts WHERE name=?", name), "登录名已使用", 409)
                self.run("INSERT INTO accounts VALUES(?,?,?,?)", name, uid, salt, proof)
            elif command == "account.password":
                self.run("UPDATE accounts SET salt=?,proof=? WHERE name=?", salt, proof, current)
                self.run("DELETE FROM sessions WHERE uid=? AND digest<>?", uid, token_hash(token))
            elif command == "account.remove":
                name = account(body.get("account"))
                require(name != current, "请先用另一登录名登录")
                require(
                    self.run("DELETE FROM accounts WHERE name=? AND uid=?", name, uid).rowcount,
                    "登录名不存在",
                    404,
                )
            elif command == "account.erase":
                require(body.get("confirm") == "DELETE", "请输入 DELETE 确认注销")
                require(
                    not self.row("SELECT 1 FROM boards WHERE uid=? AND seed IS NOT NULL", uid),
                    "请先移除已绑定的设备",
                    409,
                )
                self.run("DELETE FROM people WHERE id=?", uid)
            else:
                raise Error("未知操作", 404)
            return {"ok": True}
