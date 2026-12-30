"""Balance A/B ordering without changing a pixel's time average."""

import random
from collections import defaultdict

from .layout import bitmap, blank, clear, decode, screen, sprite
from .prepare import H, W, luma, palette


def balance(fields, inks):
    frames = [decode(f, s) for f, s in zip(fields, inks)]
    groups = defaultdict(list)
    sprites = defaultdict(set)
    ids = {}
    for y in range(H):
        for x in range(37):
            address = screen(y, x)
            for h in (0, 1):
                z = W * y + 8 * x + 4 * h
                groups[address].append(z)
                p = sprite(fields[0], y, x) if x < 36 else None
                if p is not None and p not in skip:
                    key = (p, 6 - 4 * (x % 2) - 2 * h)
                    sprites[key].add(z)
                    ids[z] = key
    free = {}
    owners = defaultdict(list)

    def swapval(frame, z, ink):
        y, x = divmod(z, W)
        addr = bitmap(y, x // 8)
        bit = 128 >> (x % 8)
        frame[addr] = (frame[addr] & ~bit) | (bit if ink else 0)

    def colors(z, f, b, idx):
        return (
            b,
            inks[idx][0],
            inks[idx][2 + (z % W) // 48] if z % W < 288 else -1,
            inks[idx][1],
        )

    def changeable(z):
        return z in ids and len(sprites[ids[z]]) == 1

    def refit(spans):
        # Assign both endpoints to each field where possible. That lets us
        # choose the order independently for individual bitmap pixels.
        values = {z: set(frames[0][z : z + 4] + frames[1][z : z + 4]) for z in spans}
        if any(len(v) > 2 for v in values.values()):
            return False
        all_inks = sorted(set.union(*values.values()))
        plans = []
        for i, m in enumerate(fields):
            plan = None
            for f in all_inks:
                if any(len(v) == 2 and f not in v for v in values.values()):
                    continue
                for b in all_inks:
                    sel = []
                    for z, v in values.items():
                        rem = v - {f}
                        allowed = colors(z, f, b, i)
                        if changeable(z):
                            if rem and next(iter(rem)) not in allowed:
                                break
                            s = allowed.index(next(iter(rem))) if rem else 0
                        else:
                            s = 0
                            if z in ids:
                                p, o = ids[z]
                                s = m[p] >> o & 3
                            if rem and next(iter(rem)) != allowed[s]:
                                break
                        sel.append(s)
                    else:
                        plan = (f, b, sel)
                        break
                if plan:
                    break
            if not plan:
                return False
            plans.append(plan)
        for i, (f, b, sel) in enumerate(plans):
            fields[i][addr] = (f << 4) | b
            for z, s in zip(spans, sel):
                if changeable(z):
                    p, o = ids[z]
                    fields[i][p] = (fields[i][p] & ~(3 << o)) | (s << o)
                for k in range(z, z + 4):
                    swapval(fields[i], k, frames[i][k] == f)
                    if frames[0][k] != frames[1][k]:
                        free[k] = True
        return True

    swappable = set()
    for addr, spans in groups.items():
        affected = [
            k for z in spans for k in range(z, z + 4) if frames[0][k] != frames[1][k]
        ]
        if not affected:
            continue
        if refit(spans):
            for k in affected:
                owners[-k - 1] = [k]
        else:
            can = True
            for z in spans:
                if z not in ids:
                    continue
                p, o = ids[z]
                a, b = [(m[p] >> o) & 3 for m in fields]
                if a != b and not changeable(z):
                    can = False
                if (a == 2 or b == 2) and inks[0][2 + (z % W) // 48] != inks[1][
                    2 + (z % W) // 48
                ]:
                    can = False
            if can:
                swappable.add(addr)
            owners[addr] = affected
    vec = {}
    for k in range(W * H):
        a, b = frames[0][k], frames[1][k]
        if a == b:
            continue
        c, d = palette[a], palette[b]
        v = luma(c) - luma(d)
        vec[k] = (v, 0.14 * (c[0] - d[0] - v), 0.105 * (c[2] - d[2] - v))

    def score(t):
        y, u, v = t
        return y * y + u * u + v * v + 0.004 * y**4

    runs = {}
    totals = defaultdict(lambda: (0, 0, 0))
    for addr, pts in owners.items():
        sums = defaultdict(lambda: [0.0, 0.0, 0.0])
        for k in pts:
            y, x = divmod(k, W)
            for w, h in ((4, 4), (2, 2), (8, 4)):
                step = 1 if w == 4 else w // 2
                for u in range(x // step, (x - w) // step, -1):
                    for v in range(y // step, (y - h) // step, -1):
                        t = sums[u, v, w]
                        for j in range(3):
                            t[j] += vec[k][j]
        runs[addr] = {}
        for pos, t in sums.items():
            norm = {2: 5.5, 4: 16, 8: 17}[pos[2]]
            val = tuple(v / norm for v in t)
            runs[addr][pos] = val
            totals[pos] = tuple(a + b for a, b in zip(totals[pos], val))
    order = [a for a in owners if a < 0 or a in swappable]
    sign = {a: 1 for a in order}
    rng = random.Random(107)
    for sweep in range(9):
        rng.shuffle(order)
        changed = 0
        for a in order:
            diff = 0
            update = {}
            for pos, (p, q, r) in runs[a].items():
                y, u, v = totals[pos]
                mult = 2 * sign[a]
                t = (y - mult * p, u - mult * q, v - mult * r)
                update[pos] = t
                diff += score(t) - score((y, u, v))
            if diff < -1e-5:
                sign[a] *= -1
                totals.update(update)
                changed += 1
        if not changed:
            break
    m, n = fields
    for addr, s in sign.items():
        if s > 0:
            continue
        if addr < 0:
            k = -addr - 1
            y, x = divmod(k, W)
            for f, field in enumerate(fields):
                swapval(field, k, frames[1 - f][k] == field[screen(y, x // 8)] >> 4)
        else:
            m[addr], n[addr] = n[addr], m[addr]
            for y, x in {divmod(z, W) for z in groups[addr] if z % 8 == 0}:
                p = bitmap(y, x // 8)
                m[p], n[p] = n[p], m[p]
            for p, o in {ids[z] for z in groups[addr] if changeable(z)}:
                t = (m[p] ^ n[p]) & (3 << o)
                m[p] ^= t
                n[p] ^= t
    final = [decode(f, s) for f, s in zip(fields, inks)]
    assert all(sorted(ab) == sorted(xy) for ab, xy in zip(zip(*frames), zip(*final)))


skip = clear(blank())
