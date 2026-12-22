"""Single-board host emulator for C protocol tests only. No real keys or radio."""
from ctypes import (
    CDLL,
    CFUNCTYPE,
    c_int,
    c_void_p,
    c_size_t,
    create_string_buffer,
    memmove,
    string_at,
)
from pathlib import Path
import hmac
from client.protocol import Session, u32

HOST = Path(__file__).resolve().parents[1] / ".work/test/session.so"
KEY = bytes(range(1, 17))
MAC = CFUNCTYPE(c_int, c_void_p, c_size_t, c_void_p, c_size_t, c_void_p)


@MAC
def hmac_sha256(key, n, p, size, out):
    digest = hmac.digest(string_at(key, n), string_at(p, size), "sha256")
    memmove(out, digest, len(digest))
    return 0


class Board:
    def __init__(self, model=1, lib=HOST):
        self.hw = CDLL(str(lib))
        self.hw.fixture_init(hmac_sha256)
        self.model = model
        self.boot()
        self.nonce = 0
        self.frames = []

    def boot(self):
        if self.hw.fixture_boot(self.model):
            raise ValueError("mount failed")

    def open(self):
        self.nonce += 1
        out = create_string_buffer(20)
        self.hw.fixture_open(bytes(range(12)) + u32(self.nonce), out)
        return out.raw

    def close(self):
        self.hw.fixture_close()

    def request(self, data):
        self.frames.append(data)
        out = create_string_buffer(244)
        n = self.hw.fixture_send(data, len(data), out)
        if not 2 <= n <= 244:
            raise AssertionError("invalid response")
        return out.raw[:n]

    async def exchange(self, data):
        return self.request(data)

    def connect(self, **kw):
        return Session(self.open(), KEY, self.exchange, **kw)
