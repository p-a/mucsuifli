"""Physical addresses within one 32 KiB field. B is offset by $8000."""

from PIL import Image

from .common import resource

W, H = 296, 200
pals = resource("palettes.json")


def page(y):
    # 1 KiB screen index after the D018 access for each line. The upper
    # bank covers 104 lines. DEC $dd02 selects the lower bank on line 104.
    # Row 12 is the bridge. Rows 15 to 19 have sprite Y retriggers.
    row, i = divmod(y, 8)
    if row < 12:
        return 16 + (7, 3, 3, 1, 0, 2, 5, 7)[i]
    if row == 12:
        return 16 + (7, 3, 3, 1, 0, 3, 2, 2)[i]
    if row == 20:
        return (10, 3, 3, 1, 0, 10, 11, 2)[i]
    if row == 19:
        return (2, 3, 3, 1, 0, 10, 10, 10)[i]
    if 15 <= row < 19:
        return (2, 3, 3, 1, 0, 10, 10, 2)[i]
    return (2, 3, 3, 1, 0, 10, 11, 2)[i]


def bitmap(y, x):
    return (y < 104) * 16384 + 8192 + 320 * (y // 8) + (x + 3) * 8 + y % 8


def screen(y, x):
    return page(y) * 1024 + 40 * (y // 8) + x + 3


def mc(y):
    return (5 + 3 * (y // 2)) % 64 if y < 124 else ((y - 124) // 2 * 3) % 63


def ptr(y, s):
    return page(y) * 1024 + 1018 + s


def sprite(m, y, x):
    base = (y < 104) * 16384 + m[ptr(y, x // 6)] * 64
    return base + (mc(y) + x // 2 % 3) % 64


def blank():
    m = bytearray(32768)
    busy = {
        i // 64
        for i in [
            *range(512),
            *range(0x1000, 0x2000),
            0x23FA,
            0x3F40,
            0x3FFF,
            0x7FFF,
            0x79FF,
        ]
    }
    for y in range(H):
        busy.add(ptr(y, 0) // 64)
        for x in range(37):
            busy.update((bitmap(y, x) // 64, screen(y, x) // 64))
    for p in sorted(set(map(page, range(H)))):
        bank = p // 16 * 256
        slots = [
            i
            for i in range(bank, bank + 256)
            if i not in busy and (i * 64 < 0x4000 or i * 64 >= 0x7040)
        ][:6]
        assert len(slots) == 6
        m[1024 * p + 1018 : 1024 * p + 1024] = bytes(s - bank for s in slots)
        busy.update(slots)
    m[page(0) * 1024 : page(0) * 1024 + 3] = bytes([255]) * 3
    m[0x23FA:0x2400] = bytes([0xFD] * 6)
    return m


def clear(m):
    # Keep the first fetch below the picture transparent.
    return {64 * m[ptr(199, s)] + o for s in range(6) for o in (51, 52, 53)}


def planes(m):
    return [
        {screen(y, x) for y in range(H) for x in range(37)},
        {bitmap(y, x) for y in range(H) for x in range(37)},
        {sprite(m, y, x) for y in range(H) for x in range(0, 36, 2)} - clear(m),
    ]


def decode(m, inks):
    result = bytearray()
    for y in range(H):
        for col in range(37):
            b = m[bitmap(y, col)]
            c = m[screen(y, col)]
            choices = [c % 16, inks[0], inks[2 + col // 6] if col < 36 else 0, inks[1]]
            s = m[sprite(m, y, col)] >> (4 - 4 * (col % 2)) if col < 36 else 0
            for j in range(8):
                result.append(
                    c >> 4 if b & (128 >> j) else choices[s >> (2 if j < 4 else 0) & 3]
                )
    return bytes(result)


def export(d, fields, inks):
    d.mkdir(exist_ok=True)
    frames = []
    for phase, m, i in zip("ab", fields, inks):
        assert len(m) == 32768
        assert not any(m[k] for k in clear(m))
        frames.append(decode(m, i))
        (d / (phase + ".bin")).write_bytes(m)
        (d / (phase + ".inks")).write_bytes(i)
        im = Image.frombytes("P", (W, H), frames[-1])
        im.putpalette(bytes(v for color in pals["c64c"] for v in color))
        im.save(d / (phase + ".png"))
    return frames
