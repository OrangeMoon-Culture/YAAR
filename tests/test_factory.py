import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zlib

from intelhex import IntelHex
from cryptography.exceptions import InvalidSignature
from client.__main__ import image_from
from client.models import HARDWARE, IDS
from tools.provision import issue, validate, OWNER_PAGE

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / ".work/images" / (ROOT / "firmware/release.txt").read_text("ascii").strip()


@unittest.skipUnless((BASE / "EF47/manifest.json").is_file(), "Build local images first")
class TestFactory(unittest.TestCase):
    def test_cli_rejects_revision_mixups(self):
        for model in HARDWARE:
            with TemporaryDirectory() as root:
                folder = Path(root)
                shutil.copytree(BASE / model, folder, dirs_exist_ok=True)
                path = folder / "manifest.json"
                data = folder / "update.bin"
                meta = json.loads(path.read_text())
                self.assertEqual(image_from(path, model), data.read_bytes())
                with self.assertRaises(ValueError):
                    image_from(path, model, meta["version"])
                with self.assertRaises(ValueError):
                    image_from(path, "AK50" if model == "EF47" else "EF47")
                image = bytearray(data.read_bytes())
                mark = 512 + int.from_bytes(image[12:16], "little") + 15
                self.assertEqual(image[mark], ord(HARDWARE[model]))
                image[mark] = ord("B")
                meta["update_sha256"] = hashlib.sha256(image).hexdigest()
                data.write_bytes(image)
                path.write_text(json.dumps(meta))
                with self.assertRaises(ValueError):
                    image_from(path, model)

    def test_key_and_family_separation(self):
        self.assertEqual(len({(BASE / m / "public.der").read_bytes() for m in HARDWARE}), len(HARDWARE))
        for model in HARDWARE:
            other = model[:4] if model.endswith(("D","E")) else model + "D"
            with TemporaryDirectory() as root:
                folder = Path(root)
                shutil.copytree(BASE / model, folder, dirs_exist_ok=True)
                manifest = folder / "manifest.json"
                meta = json.loads(manifest.read_text())
                meta.update(model=other, hardware=HARDWARE[other])
                manifest.write_text(json.dumps(meta))
                with self.assertRaises(ValueError):
                    image_from(manifest, other)
                with self.assertRaises(ValueError):
                    validate(folder)

    def test_per_board(self):
        issued = set()
        with TemporaryDirectory() as root:
            for model, number in IDS.items():
                for _ in range(2):
                    private = issue(BASE / model, Path(root))
                    meta = json.loads((private / "owner.json").read_text())
                    self.assertNotIn(meta["owner"], issued)
                    self.assertIn(model, meta["serial"])
                    issued.add(meta["owner"])
                    self.assertTrue((private / "owner.png").read_bytes().startswith(b"\x89PNG"))
                    device = IntelHex(str(private / "unit.hex"))
                    record = device.gets(OWNER_PAGE, 28)
                    self.assertEqual(record[:16].hex(), meta["owner"])
                    self.assertEqual(record[16:24], b"YAAR" + bytes((1, number, 0, 0)))
                    self.assertEqual(zlib.crc32(record[:24]), int.from_bytes(record[24:], "little"))
                    self.assertEqual(
                        device.segments()[-2:],
                        [(OWNER_PAGE, OWNER_PAGE + 28), (0x10001200, 0x10001208)],
                    )
                    self.assertEqual(device.gets(0x10001200, 8), b"\x12\0\0\0" * 2)
                    image = (BASE / model / "update.bin").read_bytes()
                    self.assertEqual(device.gets(0x10000, len(image)), image)
                    self.assertNotIn(record[:16], image)

    def test_damaged_signature_and_bad_factory_address(self):
        with TemporaryDirectory() as root:
            folder = Path(root) / "build"
            for test in (
                "signature",
                "address",
                "mixed",
                "wrong_board",
                "wrong_revision",
                "flip_reset",
                "extra_uicr",
                "no_reset",
            ):
                shutil.copytree(BASE / "AK50", folder, dirs_exist_ok=True)
                meta = json.loads((folder / "manifest.json").read_text())
                if test in ("address", "flip_reset", "extra_uicr", "no_reset"):
                    hexfile = IntelHex(str(folder / "factory.hex"))
                    if test == "no_reset":
                        del hexfile[0x10001200:0x10001208]
                    else:
                        loc = {
                            "address": 0xFF000,
                            "flip_reset": 0x10001204,
                            "extra_uicr": 0x10001208,
                        }
                        hexfile[loc[test]] = 1
                    hexfile.write_hex_file(str(folder / "factory.hex"))
                    meta["factory_sha256"] = hashlib.sha256(
                        (folder / "factory.hex").read_bytes()
                    ).hexdigest()
                elif test == "wrong_revision":
                    meta["hardware"] = "B"
                elif test == "mixed":
                    shutil.copy(BASE / "EF47/public.der", folder)
                elif test == "wrong_board":
                    meta["model"] = "EF47"
                else:
                    image = bytearray((folder / "update.bin").read_bytes())
                    image[-1] ^= 1
                    (folder / "update.bin").write_bytes(image)
                    meta["update_sha256"] = hashlib.sha256(image).hexdigest()
                (folder / "manifest.json").write_text(json.dumps(meta))
                with self.assertRaises((ValueError, InvalidSignature)):
                    validate(folder)


if __name__ == "__main__":
    unittest.main()
