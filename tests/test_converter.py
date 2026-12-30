"""Exercise the installed package, including its platform-specific executables."""

import json
import os
import random
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from mucsuifli.layout import H, W, blank, decode, planes, sprite
from mucsuifli.program import VIEWER, make_prg, pack

ROOT = Path(__file__).resolve().parents[1]


def expand(payload):
    """Reference the backwards 6510 decoder, including in-place overlap."""
    data = bytearray()
    start = 0x0801 + (VIEWER / "loader.prg").stat().st_size - 2
    pos = len(payload)
    while pos:
        pos -= 1
        control = payload[pos]
        size = (control & 127) + 1
        pos -= 1 if control & 128 else size
        assert pos >= 0
        if control & 128:
            data.extend([payload[pos]] * size)
        else:
            data.extend(reversed(payload[pos : pos + size]))
        assert start + pos <= 0xFC40 - len(data)
    return bytes(reversed(data))


class Converter(unittest.TestCase):
    def test_runs(self):
        for length in (0, 1, 2, 3, 127, 128, 129, 256, 257, 1024):
            value = bytes(length) + random.Random(41).randbytes(length) + b"z" * length
            self.assertEqual(value, expand(pack(value)))

    def test_full_height_underlay(self):
        field = blank()
        addresses = planes(field)[2]
        for y in range(H):
            for x in range(0, 36, 2):
                address = sprite(field, y, x)
                self.assertIn(address, addresses)
                field[address] = 0xAA  # Use each sprite's individual colour.
        expected = b"".join(bytes([i]) * 48 for i in range(2, 8)) + bytes(8)
        self.assertEqual(decode(field, bytes(range(8))), expected * H)

    def test_all_presets(self):
        with TemporaryDirectory() as work:
            folder = Path(work) / "test ü"
            env = os.environ.copy()
            command = [sys.executable, "-m", "mucsuifli"]
            if env.get("TEST_STANDALONE") == "1":
                (archive,) = (ROOT / "dist" / "standalone").glob("mucsuifli-*")
                install = Path(work) / "standalone ü"
                if archive.suffix == ".zip":
                    shutil.unpack_archive(archive, install)
                else:
                    shutil.unpack_archive(archive, install, filter="data")
                self.assertEqual(
                    (install / "licenses" / "MUCSUIFLI.txt").read_bytes(),
                    (ROOT / "LICENSE").read_bytes(),
                )
                binary = "mucsuifli.exe" if os.name == "nt" else "mucsuifli"
                command = [install / binary]
                env["PATH"] = ""
                for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV"):
                    env.pop(key, None)
            args = [
                *command,
                ROOT / "examples" / "sources" / "prism.png",
                "-p",
                "all",
                "-o",
                folder,
            ]
            subprocess.run(args, cwd=work, env=env, check=True)
            self.assertNotEqual(
                subprocess.run(
                    args, cwd=work, env=env, check=False, capture_output=True
                ).returncode,
                0,
            )
            for preset, limit in (("loud", 210), ("rich", 101), ("quiet", 65)):
                with self.subTest(preset=preset):
                    self.check_output(folder / preset, limit)

    def check_output(self, path, limit):
        fields = [(path / f"{f}.bin").read_bytes() for f in "ab"]
        inks = [(path / f"{f}.inks").read_bytes() for f in "ab"]
        for phase, m, i in zip("ab", fields, inks):
            self.assertEqual(len(m), 32768)
            with Image.open(path / f"{phase}.png") as im:
                self.assertEqual(im.size, (W, H))
                self.assertEqual(im.tobytes(), decode(m, i))
        with Image.open(path / "average.png") as im:
            self.assertEqual(im.size, (W, H))
        metrics = json.loads((path / "metrics.json").read_text())
        self.assertLessEqual(metrics["max_delta_y"], limit)
        self.assertGreater(metrics["changed"], 0)
        self.assertGreater(metrics["shades"], 16)
        prg = (path / "picture.prg").read_bytes()
        self.assertEqual(prg, make_prg(fields, inks))
        header = (VIEWER / "loader.prg").read_bytes()
        self.assertEqual(prg[: len(header) - 2], header[:-2])
        self.assertEqual(
            int.from_bytes(prg[len(header) - 2 : len(header)], "little"),
            0x801 + len(prg) - 2,
        )
        data = expand(prg[len(header) :])
        self.assertEqual(len(data), 0xFC40 - 0x2000)
        self.assertIn(inks[1] + inks[0], data[0x7000:0x8000])
        self.assertEqual(
            data[0x8000:],
            fields[1][0x2000:0x5000]
            + fields[0][0x800:0xC00]
            + fields[1][0x5400:0x5800]
            + fields[0][0xC00:0x1000]
            + fields[1][0x5C00:0x7C40],
        )
