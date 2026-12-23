"""Local-first, same-origin HTTP server. Internet deployments require separate operations work."""
from __future__ import annotations
from collections import defaultdict, deque
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import base64
import json
import logging
import mimetypes
import re
import ssl
import secrets
import threading
import time
from urllib.parse import urlsplit
from .service import execute, PUBLIC_VERSION
from .store import Error, require, database

WEB = Path(__file__).resolve().parents[1] / "web"
MAX_REQUEST = 98304
ALLOWED_EXT = {
    ".html",
    ".css",
    ".js",
    ".svg",
    ".wasm",
    ".json",
    ".png",
    ".webmanifest",
    ".ico",
    ".txt",
    ".woff2",
}
TYPES = {
    ".webmanifest": "application/manifest+json",
    ".wasm": "application/wasm",
    ".js": "text/javascript",
}


class Rate:
    def __init__(self):
        self.history = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, address, group, cap):
        now = time.monotonic()
        with self.lock:
            q = self.history[(address, group)]
            while q and now - q[0] >= 60:
                q.popleft()
            require(len(q) < cap, "操作频繁，请稍后再试", 429)
            q.append(now)
            if len(self.history) > 2048:
                for k in [k for k, v in self.history.items() if not v or now - v[-1] >= 60]:
                    del self.history[k]


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def __init__(
        self,
        address,
        path,
        *,
        cert=None,
        key=None,
        public_origin=None,
        demo=False,
        updates=None,
    ):
        self.path = path
        self.demo = demo
        self.updates = {}
        if updates:
            from tools.provision import validate
            from client.models import HARDWARE

            for model in HARDWARE:
                folder = Path(updates) / model
                if not folder.exists():
                    continue
                manifest, _ = validate(folder)
                require(manifest["model"] == model, "固件目录板型不符")
                self.updates[model] = {
                    "manifest": manifest,
                    "image": base64.b64encode((folder / "update.bin").read_bytes()).decode(),
                }
            require(bool(self.updates), "没有找到可用的板型和固件")
        self.rate = Rate()
        self.demo_id = secrets.token_hex(8) if self.demo else None
        self.secure = bool(cert and key)
        self.public_origin = public_origin
        if not self.secure and address[0] not in ("127.0.0.1", "localhost"):
            raise ValueError("跨设备访问请配置 HTTPS 证书与私钥")
        if public_origin:
            url = urlsplit(public_origin)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.path
                or url.query
                or url.fragment
                or url.username
            ):
                raise ValueError("请输入不带路径的 https 站点域名")
        super().__init__(address, Handler)
        if self.secure:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(cert, key)
            self.socket = context.wrap_socket(self.socket, server_side=True)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "YAAR"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(25)

    def log_message(self, fmt, *args):
        # Do not put the caller's URL, cookies, credentials or raw frames into logs.
        return

    def header_rules(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Permissions-Policy",
            "geolocation=(), microphone=(), camera=(self), bluetooth=(self)",
        )
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self'; script-src 'self' 'wasm-unsafe-eval'; "
            "img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; font-src 'self'; "
            "media-src 'self' blob:; worker-src 'self'; base-uri 'none'; object-src 'none'; "
            "frame-ancestors 'none'; form-action 'self'",
        )

    def send(self, data, typ, status=200, session=None):
        self.send_response(status)
        self.header_rules()
        if session is not None:
            require(re.fullmatch(r"[a-zA-Z0-9_-]*", session), "无效会话")
            flags = "; HttpOnly; SameSite=Strict; Path=/; Max-Age=" + ("2592000" if session else "0")
            if self.server.secure or self.server.public_origin:
                flags += "; Secure"
            self.send_header("Set-Cookie", "yaar=" + session + flags)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def reply(self, obj, status=200, session=None):
        data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf8")
        self.send(data, "application/json; charset=utf-8", status, session)

    def verify_host(self):
        authority = self.headers.get("Host", "")
        scheme = "https" if self.server.secure else "http"
        origin = self.server.public_origin or scheme + "://" + authority
        require(
            authority and len(authority) < 260 and not re.search(r"[/@\\?#\s]", authority),
            "主机地址无效",
            403,
        )
        if self.server.public_origin:
            require(authority.lower() == urlsplit(origin).netloc.lower(), "域名不符合配置", 403)
        elif not self.server.secure:
            require(
                authority.lower()
                in (
                    f"127.0.0.1:{self.server.server_port}",
                    f"localhost:{self.server.server_port}",
                    *(["localhost", "127.0.0.1"] if self.server.server_port == 80 else []),
                ),
                "请从本机访问",
                403,
            )
        if self.command in ("GET", "HEAD"):
            return
        supplied = self.headers.get("Origin")
        require(not supplied or supplied.lower() == origin.lower(), "不接受跨站请求", 403)
        require(
            self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin"),
            "仅限同源页面",
            403,
        )

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            self.verify_host()
            name = urlsplit(self.path).path
            if name == "/api/version":
                self.reply(
                    {
                        "version": PUBLIC_VERSION,
                        "has_session": bool(SimpleCookie(self.headers.get("Cookie", "")).get("yaar")),
                        "demo": self.server.demo,
                        "demo_id": self.server.demo_id,
                        "firmware": {
                            m: u["manifest"]["version"] for m, u in self.server.updates.items()
                        },
                    }
                )
                return
            if name == "/":
                name = "/index.html"
            require(
                re.fullmatch(r"/[a-zA-Z0-9][a-zA-Z0-9_./-]*", name) and ".." not in name,
                "找不到页面",
                404,
            )
            file = (WEB / name.lstrip("/")).resolve()
            require(
                file.is_relative_to(WEB) and file.suffix in ALLOWED_EXT and file.is_file(),
                "找不到页面",
                404,
            )
            typ = (
                TYPES.get(file.suffix)
                or mimetypes.guess_type(file.name)[0]
                or "application/octet-stream"
            )
            self.send(
                file.read_bytes(),
                typ + ("; charset=utf-8" if typ.startswith("text/") else ""),
            )
        except Error as exc:
            self.reply({"error": str(exc)}, exc.status)
        except CookieError:
            self.reply({"error": "会话标识无效"}, 400)
        except (ConnectionResetError, BrokenPipeError, TimeoutError):
            self.close_connection = True

    def do_POST(self):
        try:
            require(
                not self.headers.get("Transfer-Encoding")
                and len(self.headers.get_all("Content-Length", [])) == 1,
                "请求长度不明确",
                400,
            )
            length = self.headers.get("Content-Length", "")
            require(
                re.fullmatch("[0-9]{1,7}", length) and int(length) <= MAX_REQUEST * 2,
                "请求过大",
                413,
            )
            # Drain a bounded body before a 4xx response. Closing with unread input can reset
            # the socket before the browser sees the error, particularly on Windows.
            payload = self.rfile.read(int(length))
            require(len(payload) == int(length), "请求不完整")
            require(len(payload) <= MAX_REQUEST, "请求过大", 413)
            self.verify_host()
            require(self.headers.get("X-YAAR") == "1", "缺少客户端版本", 403)
            require(self.headers.get_content_type() == "application/json", "请使用 JSON", 415)
            require(re.fullmatch("/api/[a-z.]{1,36}", self.path), "找不到接口", 404)
            action = self.path[5:]
            auth = action in ("login", "register") or action.startswith("account.")
            self.server.rate.allow(
                self.client_address[0], "auth" if auth else "app", 24 if auth else 480
            )
            try:
                body = json.loads(payload.decode("utf-8"))
                # Reject surrogate escapes before they reach SQLite or a name in a download.
                json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf8")
            except (UnicodeError, ValueError, RecursionError):
                raise Error("JSON 内容不正确") from None
            token = SimpleCookie(self.headers.get("Cookie", "")).get("yaar")
            if action == "firmware":
                with database(self.server.path) as db:
                    db.session(token.value if token else None)
                model = body.get("model") if type(body) is dict else None
                require(
                    isinstance(model, str) and model in self.server.updates,
                    "未提供该板型的固件",
                    404,
                )
                self.reply(self.server.updates[model])
                return
            if self.server.demo and action == "demo.peers":
                from .demo import bench

                self.reply(bench(self.server.path, token.value if token else None))
                return
            if self.server.demo and action == "demo":
                from .demo import sign_in

                token = sign_in(self.server.path, body)
                self.reply({"ok": True}, session=token)
                return
            result, session = execute(self.server.path, action, body, token.value if token else None)
            self.reply(result, session=session)
        except Error as exc:
            self.close_connection = True
            self.reply({"error": str(exc)}, exc.status)
        except CookieError:
            self.close_connection = True
            self.reply({"error": "请重新登录"}, 401)
        except (ConnectionResetError, BrokenPipeError, TimeoutError):
            self.close_connection = True
        except Exception:
            logging.exception("Station command failed")
            self.close_connection = True
            self.reply({"error": "数据库或服务异常，原始批次可重试"}, 500)
