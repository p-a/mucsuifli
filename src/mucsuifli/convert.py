import json
import math
from collections import Counter

from PIL import Image

from .layout import H, W, export
from .prepare import WIDTH, gap, luma, mean, pal


def measure(frames):
    a, b = frames
    counts = Counter(tuple(sorted(ab)) for ab in zip(a, b))
    # Distinct pairs can share the same RGB midpoint (e.g. 1/11 and
    # 12/15). Sum before testing frequency. Use doubles of the midpoint
    # to retain half steps without any rounding.
    shades = Counter()
    for (i, j), n in counts.items():
        key = tuple(a + b for a, b in zip(pal[1][i], pal[1][j]))
        shades[key] += n
    res = {
        "shades": len(shades),
        "changed": sum(n for (i, j), n in counts.items() if i != j),
        "frequent": sum(n >= 16 for n in shades.values()),
        "max_delta_y": round(max(gap(i, j) for i, j in counts), 2),
    }
    for model, palette in zip(("c64", "c64c"), pal):
        delta = [[luma(c) - luma(d) for d in palette] for c in palette]
        diff = [delta[x][y] for x, y in zip(a, b)]

        def rms(l):
            return round(math.sqrt(sum(t * t for t in l) / len(l)), 3)

        def spatial(side, values):
            # Sum all sliding windows without rounding individual pixels.
            sums = [0] * ((WIDTH + 1) * 201)
            for y in range(200):
                n = 0
                for x in range(WIDTH):
                    n += values[y * WIDTH + x]
                    sums[(y + 1) * 297 + x + 1] = sums[y * 297 + x + 1] + n
            return [
                (sums[i] + sums[i + side * 298] - sums[i + side] - sums[i + side * 297])
                / (side * side)
                for y in range(201 - side)
                for i in range(y * 297, y * 297 + 297 - side)
            ]

        s = sorted(abs(i) for i in spatial(4, diff))
        r = spatial(4, [palette[x][0] - palette[y][0] for x, y in zip(a, b)])
        blue = spatial(4, [palette[x][2] - palette[y][2] for x, y in zip(a, b)])
        res[model] = {
            "pixel": rms(diff),
            "local": rms(s),
            "p99": round(s[int(0.99 * len(s))], 2),
            "peak": round(s[-1], 2),
            "red4": rms(r),
            "blue4": rms(blue),
        }
    res["pairs"] = {f"{i}/{j}": n for (i, j), n in counts.most_common() if i != j}
    return res


def save(d, fields, inks):
    frames = export(d, fields, inks)
    metrics = measure(frames)
    (d / "metrics.json").write_text(json.dumps(metrics, indent=2))
    a = Image.new("RGB", (W, H))
    a.putdata(
        [tuple(int(v) for v in mean(pal[1][x], pal[1][y])) for x, y in zip(*frames)]
    )
    a.save(d / "average.png")
    return metrics
