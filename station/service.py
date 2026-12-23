"""One command boundary for the HTTP UI, CLI and host tests."""
from .store import database, Error, require, token_hash, integer
from . import intake, journal, social, exchange
import time

PUBLIC_VERSION = "1.0.0"
READ_ONLY = frozenset({"history", "card", "batches", "export", "anchor.list"})


def execute(path, action, body, token=None, clock=time.time):
    require(type(body) is dict, "需要 JSON 对象")
    with database(path, clock) as db:
        if action in ("register", "login"):
            token = db.create(body) if action == "register" else db.login(body)
            return {"ok": True}, token
        if action.startswith("account."):
            return db.change_account(token, action, body), "" if action == "account.erase" else None
        with db.transaction(action not in READ_ONLY):
            user = db.session(token)
            uid = user["uid"]
            if action == "logout":
                db.run("DELETE FROM sessions WHERE digest=?", token_hash(token))
                return {"ok": True}, ""
            if action not in READ_ONLY:
                db.visit_day(uid)
            if action == "home":
                out = journal.home(db, uid, user["account"])
            elif action == "profile":
                out = social.update_profile(db, uid, body)
            elif action.startswith("device."):
                out = intake.device_action(db, uid, action, body)
            elif action.startswith("exchange."):
                out = exchange.handle(db, uid, action, body)
            elif action == "upload":
                out = intake.upload(db, uid, body)
            elif action == "history":
                out = journal.timeline(db, uid, body)
            elif action == "note":
                out = journal.edit_note(db, uid, body)
            elif action == "find":
                out = social.find(db, uid, body)
            elif action == "contact":
                out = social.contact(db, uid, body)
            elif action == "card":
                out = social.profile_card(db, uid, db.tag_id(body.get("tag"), uid))
            elif action == "mark":
                maximum = integer(body.get("through"), 1, 2**63 - 1)
                db.run("UPDATE notices SET seen=1 WHERE uid=? AND id<=?", uid, maximum)
                out = {"ok": True}
            elif action == "export":
                out = journal.export_batch(db, uid, body)
            elif action == "batches":
                out = {"items": journal.batches(db, uid)}
            elif action == "anchor.list":
                out = {"items": journal.anchors(db)}
            else:
                raise Error("找不到这项操作", 404)
        # Commit (including the FULL sync) succeeds before a device receipt leaves this function.
        return out, None
