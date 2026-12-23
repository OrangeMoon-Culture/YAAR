"""Run a private single-host installation, a disposable demo, or manage local lighthouses."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import webbrowser

from .httpd import Server
from .store import initialize, database, Error
from .journal import publish_anchor

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / ".work/private/encounters.sqlite"


def main():
    ap = argparse.ArgumentParser(description="YAAR 回声通行证 · 本地站点")
    ap.add_argument("--db", type=Path, default=DEFAULT)
    sub = ap.add_subparsers(dest="cmd")
    serve = sub.add_parser("serve", help="启动应用")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8723)
    serve.add_argument("--open", action="store_true", help="在默认浏览器中打开")
    serve.add_argument("--demo", action="store_true", help="生成临时演示数据，退出后删除")
    serve.add_argument("--cert", type=Path)
    serve.add_argument("--key", type=Path)
    serve.add_argument("--origin", help="反向代理或 HTTPS 域名，如 https://pass.example.org")
    serve.add_argument("--updates", type=Path, help="可信固件目录，可含 AK50、EF47、AK50D、EF47D、AK50E、EF47E 子目录")
    sub.add_parser("devices", help="列出本地已绑定的匿名设备索引，不列凭据")
    edit = sub.add_parser("anchor", help="在已绑定的公开设备上登记活动灯塔")
    edit.add_argument("unit")
    edit.add_argument("number", type=int)
    edit.add_argument("name")
    edit.add_argument("city")
    edit.add_argument("address")
    edit.add_argument("--until", type=int, default=0, help="结束时间，Unix 秒，默认长期")
    remove = sub.add_parser("remove-anchor")
    remove.add_argument("number", type=int)
    backup = sub.add_parser("backup", help="备份完整站点数据库到本地新文件")
    backup.add_argument("file", type=Path)
    args = ap.parse_args()
    if args.cmd is None:
        args = ap.parse_args([*sys.argv[1:], "serve"])
    with ExitStack() as stack:
        if args.cmd == "serve" and args.demo:
            if args.host not in ("127.0.0.1", "localhost") or args.origin or args.updates or args.cert:
                ap.error("演示仅限本机，使用独立的临时数据库，不提供固件")
            from .demo import install

            folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="YAAR-demo-")))
            path = initialize(folder / "demo.sqlite")
            install(path)
        else:
            path = initialize(args.db)
        if args.cmd == "serve":
            if bool(args.key) != bool(args.cert):
                ap.error("证书与私钥需同时指定")
            server = Server(
                (args.host, args.port),
                path,
                key=args.key,
                cert=args.cert,
                public_origin=args.origin,
                demo=args.demo,
                updates=args.updates,
            )
            stack.callback(server.server_close)
            url = (
                args.origin
                or ("https" if server.secure else "http") + f"://{args.host}:{server.server_port}"
            )
            print("YAAR |", url, "|", "临时演示" if args.demo else "本地站点", flush=True)
            if args.open:
                webbrowser.open(url)
            server.serve_forever()
        elif args.cmd == "backup":
            with args.file.open("xb"):
                pass
            dst = sqlite3.connect(args.file)
            stack.callback(dst.close)
            with database(path) as db:
                db.db.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise Error("备份文件完整性检查失败")
            print("完成站点备份，请私密保管该文件")
        else:
            with database(path) as db, db.transaction():
                if args.cmd == "devices":
                    for d in db.rows("SELECT unit,model,label FROM boards WHERE seed IS NOT NULL"):
                        print(json.dumps(dict(d), ensure_ascii=False))
                elif args.cmd == "anchor":
                    publish_anchor(
                        db, args.unit, args.number, args.name, args.city, args.address, args.until
                    )
                    print("已登记灯塔。请在硬件控制页将这台设备切换至灯塔模式并设置相同的编号。")
                elif args.cmd == "remove-anchor":
                    print("移除条数", db.run("DELETE FROM anchors WHERE number=?", args.number).rowcount)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (ValueError, Error, OSError, sqlite3.Error) as error:
        sys.exit(str(error))
