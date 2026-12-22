"""Durable offline receipt. Run on a private local disk, not a public sync folder."""
import os
import json
import tempfile
import base64
import hashlib
from pathlib import Path
from .protocol import crc, records


def save_offline(batch, folder: Path):
    raw = base64.b64decode(batch["data"], validate=True)
    if len(raw) != 20 * batch["count"] or crc(raw) != batch["crc"]:
        raise ValueError("保存前批次校验失败")
    receipt = {k: batch[k] for k in ("unit", "generation", "count", "crc")}
    receipt["sha256"] = hashlib.sha256(raw).hexdigest()
    unit = receipt["unit"]
    if (
        not isinstance(unit, str)
        or len(unit) != 24
        or not all(c in "0123456789abcdef" for c in unit)
    ):
        raise ValueError("无效的匿名设备索引")
    gen = receipt["generation"]
    if type(gen) is not int or not 0 <= gen < 2**32:
        raise ValueError("无效的批次号")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = folder / f"{unit}-{gen:08x}-{receipt['sha256']}.json"
    body = (
        json.dumps(
            dict(version=1, batch=batch, receipt=receipt, rows=list(records(raw))),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ).encode("utf8")
        + b"\n"
    )
    if name.exists():
        if name.read_bytes() != body:
            raise OSError("同名历史文件校验失败，请保留该文件并检查存储")
    else:
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as out:
                temp = Path(out.name)
                out.write(body)
                out.flush()
                os.fsync(out.fileno())
            os.replace(temp, name)
        finally:
            if temp:
                temp.unlink(missing_ok=True)
        if hasattr(os, "O_DIRECTORY"):
            fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        if name.read_bytes() != body:
            raise OSError("写入后回读失败")
    return receipt
