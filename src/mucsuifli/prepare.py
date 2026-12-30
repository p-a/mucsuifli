"""Generate the photograph targets and all physical VIC constraints."""

from .layout import H, W, bitmap, blank, clear, pals, screen, sprite

WIDTH = W
LINES = range(H)
pal = [pals[model] for model in ("c64", "c64c")]


def luma(rgb):
    return sum(i * j for i, j in zip(rgb, (0.299, 0.587, 0.114)))


def gap(a, b):
    return max(abs(luma(p[a]) - luma(p[b])) for p in pal)


def mean(a, b):
    return tuple((i + j) / 2 for i, j in zip(a, b))


def yuv(rgb):
    y = luma(rgb)
    return y, rgb[0] - y, rgb[2] - y


palette = [mean(*c) for c in zip(*pal)]


def lowpass(source):
    # Local luminance for contrast compensation at the final raster size.
    stride = WIDTH + 1
    sums = [0.0] * (stride * 201)
    for y in LINES:
        v = 0
        for x in range(WIDTH):
            v += luma(source.getpixel((x, y)))
            sums[stride * (y + 1) + x + 1] = sums[stride * y + x + 1] + v

    def region(x, y, r):
        x0, x1 = max(0, x - r), min(WIDTH, x + r + 1)
        y0, y1 = max(0, y - r), min(200, y + r + 1)
        return (
            sums[y1 * stride + x1]
            + sums[y0 * stride + x0]
            - sums[y0 * stride + x1]
            - sums[y1 * stride + x0]
        ) / ((x1 - x0) * (y1 - y0))

    return [
        [(region(x, y, 3) + region(x, y, 12)) / 2 for x in range(WIDTH)] for y in LINES
    ]


def tones(rgb, lift, edge=0, light=0):
    y = luma(rgb)
    # Open the compressed range of the photograph, retaining dark shadows.
    v = y + lift * max(0, min((y - 4) * 0.43, (255 - y) * 0.365))
    v += edge + light * min(y / 45, (255 - y) / 200)
    return tuple(max(0, min(255, v + 1.05 * (c - y))) for c in rgb)


BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))


def prepare(out, source):
    local = lowpass(source)
    fields = blank()
    forbidden = clear(fields)
    with (out / "input.txt").open("w") as f:
        for c in palette:
            print(*c, file=f)
        for a in range(16):
            print(*(gap(a, b) for b in range(16)), file=f)
        for y in range(H):
            for j in range(37):
                addr = sprite(fields, y, j) if j < 36 else None
                print(
                    screen(y, j),
                    bitmap(y, j),
                    4 * addr + 2 * (j % 2) if addr and addr not in forbidden else -1,
                    file=f,
                )
                for x in range(j * 8, j * 8 + 8):
                    rgb = source.getpixel((x, y))
                    edge = max(-26, min(36, 0.53 * (luma(rgb) - local[y][x])))
                    lum, u, v = yuv(tones(rgb, 0.54, edge, 12))
                    print(
                        round(lum, 3),
                        round(u * 1.17, 3),
                        round(v * 1.17, 3),
                        BAYER[y % 4][x % 4] - 7.5,
                        BAYER[(y + 2) % 4][(x + 1) % 4] - 7.5,
                        BAYER[(y + 1) % 4][(x + 1) % 4] - 7.5,
                        file=f,
                    )
