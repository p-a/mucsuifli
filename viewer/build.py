"""Regenerate the bundled PAL code with Dropkick, only after assembly changes."""

import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent
dest = root.parent / "src" / "mucsuifli" / "viewer"


def build(assembler):
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("loader", "player"):
            path = Path(tmp) / f"{name}.prg"
            subprocess.run(
                [
                    assembler,
                    root / f"{name}.asm",
                    "-o",
                    path,
                    "-symbolfiledir",
                    tmp,
                ],
                check=True,
            )
            data = path.read_bytes()
            if name == "loader":
                assert data[:2] == b"\x01\x08" and data[-2:] == bytes(2)
                (dest / "loader.prg").write_bytes(data)
            else:
                assert data[:2] == b"\x00\x90" and len(data) <= 4098
                assert data.count(b"\xff" * 16) == 1
                (dest / "player.bin").write_bytes(data[2:])


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "dropkick")
