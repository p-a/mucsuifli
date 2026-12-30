"""Build a self-contained PAL PRG without a host assembler or external packer."""

from itertools import groupby

from .common import ROOT

VIEWER = ROOT / "viewer"


def pack(data):
    """Write literal/repeat blocks with trailing counts for the backwards loader."""
    stream = bytearray()
    literals = bytearray()

    def flush():
        if literals:
            stream.extend(literals)
            stream.append(len(literals) - 1)
            literals.clear()

    for value, run in groupby(data):
        count = sum(1 for _ in run)
        if count >= 3:
            flush()
            while count:
                length = min(128, count)
                stream.extend((value, 0x80 + length - 1))
                count -= length
        else:
            for _ in range(count):
                literals.append(value)
                if len(literals) == 128:
                    flush()
    flush()
    return stream


def make_prg(fields, inks):
    a, b = fields
    if len(a) != 32768 or len(b) != 32768:
        raise ValueError("Expected two 32 KiB fields")
    # Earlier releases tagged remapped sprite data in this unused byte.
    if a[0x7BFE] or b[0x7BFE]:
        raise ValueError("Use the original fields for pictures with remapped sprites")
    if len(inks) != 2 or any(len(i) != 8 or max(i) > 15 for i in inks):
        raise ValueError("Expected eight VIC colour indices per field")
    ram = bytearray(a + b)
    player = (VIEWER / "player.bin").read_bytes()
    player = player.replace(bytes([255]) * 16, inks[1] + inks[0])
    if any(ram[0x1000:0x2000] + ram[0x9000:0xA000] + ram[0xFC40:]):
        raise ValueError("Field data overlaps the viewer")
    # Keep the low RAM free for BASIC and the depacker until the viewer starts.
    for i, base in enumerate((0x5000, 0x5800, 0xD000, 0xD800)):
        if any(ram[base : base + 1024]):
            raise ValueError("Field data overlaps staging pages")
        ram[base : base + 1024] = ram[i * 1024 : i * 1024 + 1024]
    ram[0x9000 : 0x9000 + len(player)] = player
    stream = pack(ram[0x2000:0xFC40])
    loader = (VIEWER / "loader.prg").read_bytes()
    # The worst case is one extra count per 128 bytes and one extra
    # partial literal block per run, paid for by that run's savings.
    end = 0x0801 + len(loader) - 2 + len(stream)
    if end > 0xD000:
        raise ValueError("Image too large to load below I/O")
    return loader[:-2] + end.to_bytes(2, "little") + stream
