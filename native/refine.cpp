// Optimise the actual 6510 data after the initial two-field fit.
// The cost is quadratic. For a change d the exact change in e'Ke is
// d'(2Ke + Kd). Keep Ke up to date at all pixels so small moves are cheap.
#include "field.hpp"
#include <random>
// A seeded std::shuffle still varies between C++ libraries. Draw from
// the low bits with rejection to keep the original Mac visit order.
void visitOrder(vector<int> &items, mt19937 &rng) {
  for (size_t i = 0; i + 1 < items.size(); ++i) {
    const auto remaining = items.size() - i;
    unsigned mask = 1;
    while (mask < remaining - 1)
      mask = (mask << 1) | 1;
    unsigned offset;
    do {
      offset = rng() & mask;
    } while (offset >= remaining);
    swap(items[i], items[i + offset]);
  }
}

struct Error {
  Vec image, pulse;
  float busy; // spatial density of flickering pixels, kept unsigned
  Error operator+(Error b) const {
    return {image + b.image, pulse + b.pulse, busy + b.busy};
  }
  Error operator-(Error b) const {
    return {image - b.image, pulse - b.pulse, busy - b.busy};
  }
  Error operator*(float f) const { return {image * f, pulse * f, busy * f}; }
  float dot(Error b) const {
    return image.y * b.image.y + image.u * b.image.u + image.v * b.image.v +
           pulse.y * b.pulse.y + pulse.u * b.pulse.u + pulse.v * b.pulse.v +
           busy * b.busy;
  }
};
struct Kernel {
  float space, time, area;
  Error operator*(Error a) const {
    return {a.image * space, a.pulse * time, a.busy * area};
  }
} K[4][4];
Error feature[256], gradient[N];
float weights[256];
float extra[256], sensitivity[N], costHere[N][256];
unsigned char payload[2][32768];
vector<int> spans[32768];
vector<int> tiles;
inline int pixel(int f, int b, int m) {
  return ((m & 2 ? f : b) & 240) | ((m & 1 ? f : b) & 15);
}
void spreadError(int z, Error d) {
  int x = z % W, y = z / W;
  for (int j = max(-3, -y); j <= min(3, H - 1 - y); j++) {
    int p = z + j * W;
    for (int i = max(-3, -x); i <= min(3, W - 1 - x); i++) {
      gradient[p + i] = gradient[p + i] + K[abs(j)][abs(i)] * d;
    }
  }
}
struct Move {
  float price = 0;
  int count = 0;
  struct Point {
    int z, p;
    Error d;
  };
  Point pts[32];
  void add(int z, int p) {
    int q = pairval[z];
    if (p == q)
      return;
    Error d = feature[p] - feature[q];
    price += costHere[z][p] - costHere[z][q] + d.dot(gradient[z] * 2 + d);
    for (int i = 0; i < count; i++) {
      int u = pts[i].z;
      int y = abs(u / W - z / W), x = abs(u % W - z % W);
      if (x < 4 && y < 4)
        price += 2 * d.dot(K[y][x] * pts[i].d);
    }
    assert(count < 32);
    pts[count++] = {z, p, d};
  }
  void commit() const {
    for (int i = 0; i < count; i++) {
      auto pt = pts[i];
      pairval[pt.z] = pt.p;
      spreadError(pt.z, pt.d);
    }
  }
};
int choices(int z, int *v) {
  auto &cell = cells[matrix[z]];
  auto &g = groups[key[z]];
  int b = selectBg(g, g.sel, cell.bg);
  int n = 0;
  for (int i = 0; i < 4; i++) {
    int p = pixel(cell.fg, b, i);
    if (weights[p] < 1e5 && p != pairval[z])
      v[n++] = i;
  }
  return n;
}
int value(int z, int mask) {
  auto &c = cells[matrix[z]];
  auto &g = groups[key[z]];
  return pixel(c.fg, selectBg(g, g.sel, c.bg), mask);
}
void tweakBits(int z, int w = -1) {
  int v[4], u[4];
  int n = choices(z, v), m = w < 0 ? 0 : choices(w, u);
  float price = -.002f;
  int b = -1, c = -1;
  Move best;
  for (int i = 0; i < n; i++) {
    Move a;
    a.add(z, value(z, v[i]));
    if (w < 0) {
      if (a.price < price) {
        best = a;
        b = v[i];
        price = a.price;
      }
    } else {
      for (int j = 0; j < m; j++) {
        Move t = a;
        t.add(w, value(w, u[j]));
        if (t.price < price) {
          best = t;
          b = v[i];
          c = u[j];
          price = t.price;
        }
      }
    }
  }
  if (b >= 0) {
    best.commit();
    masks[z] = b;
    if (w >= 0)
      masks[w] = c;
  }
}
// Change a complete physical colour byte, including aliases on other lines.
void recolor(int idx, bool fore) {
  auto &cell = cells[idx];
  int &which = fore ? cell.fg : cell.bg;
  int pos[32], bits[32], size = 0;
  for (int z : spans[idx]) {
    int s = groups[key[z]].sel;
    int f = fore ? masks[z]
                 : ((3 - masks[z]) & ((s >= 4 ? 0 : 2) | (s % 4 ? 0 : 1)));
    if (f) {
      pos[size] = z;
      bits[size++] = (f >> 1) * 240 + (f & 1) * 15;
    }
  }
  if (!size)
    return;
  Move best;
  int chosen = which;
  for (int a = 0; a < 256; a++) {
    if (a == which)
      continue;
    Move t;
    for (int j = 0; j < size; j++) {
      int z = pos[j], p = (pairval[z] & ~bits[j]) | (a & bits[j]);
      if (weights[p] > 1e5) {
        t.price = 1e8;
        break;
      }
      t.add(z, p);
    }
    if (t.price < best.price - .002) {
      best = t;
      chosen = a;
    }
  }
  best.commit();
  which = chosen;
}
void reSprite(int k) {
  auto &g = groups[k];
  int which = g.sel;
  Move best;
  for (int s = 0; s < 16; s++)
    if (s != g.sel) {
      Move t;
      for (int x : g.loc) {
        auto &c = cells[matrix[x]];
        int b = selectBg(g, s, c.bg);
        for (int z = x; z < x + 4; z++)
          t.add(z, pixel(c.fg, b, masks[z]));
      }
      if (t.price < best.price - .002) {
        best = t;
        which = s;
      }
    }
  best.commit();
  g.sel = which;
}
// Swapping both bitplanes at a shared matrix can reverse the local phase
// without touching the displayed mean. Only allow unconstrained sprites.
void phase(int idx) {
  auto &c = cells[idx];
  Move t;
  for (int z : spans[idx]) {
    auto &g = groups[key[z]];
    if (g.sel % 4 != g.sel / 4 && g.loc.size() != 1)
      return;
    if ((g.sel % 4 == 2 || g.sel / 4 == 2) &&
        inks[0][g.strip + 2] != inks[1][g.strip + 2])
      return;
    int p = pairval[z];
    t.add(z, p / 16 + (p % 16) * 16);
  }
  if (t.price >= -.002)
    return;
  for (int z : spans[idx])
    masks[z] = masks[z] / 2 + (masks[z] % 2) * 2;
  for (int k : c.groups) {
    int &s = groups[k].sel;
    s = s / 4 + 4 * (s % 4);
  }
  for (int *p : {&c.fg, &c.bg})
    *p = *p / 16 + (*p % 16) * 16;
  t.commit();
}
void load(const char *from) {
  FILE *fp = fopen(from, "rb");
  assert(fp);
  for (int f = 0; f < 2; f++) {
    for (int i = 0; i < 8; i++)
      inks[f][i] = fgetc(fp);
    size_t n = fread(payload[f], 1, 32768, fp);
    assert(n == 32768);
  }
  fclose(fp);
  for (int start = 0; start < N; start += 8) {
    int idx, m, k;
    scanf("%d%d%d", &idx, &m, &k);
    auto &cell = cells[idx];
    if (spans[idx].empty()) {
      ids.push_back(idx);
      cell.fg = (payload[0][idx] & 240) + (payload[1][idx] >> 4);
      cell.bg = 16 * (payload[0][idx] & 15) + (payload[1][idx] & 15);
    }
    for (int z = start; z < start + 8; z++) {
      matrix[z] = idx;
      bmp[z] = m;
      int q = key[z] = k < 0 ? 131072 + z / 4 : k + (z % 8) / 4;
      auto &g = groups[q];
      if (!(z % 4)) {
        if (q < 131072 && g.loc.empty()) {
          tiles.push_back(q);
          int off = 6 - 2 * (q % 4);
          g.sel = ((payload[0][q / 4] >> off) & 3) * 4 +
                  ((payload[1][q / 4] >> off) & 3);
        }
        g.strip = z % W / 48;
        g.loc.push_back(z);
        if (find(cell.groups.begin(), cell.groups.end(), q) ==
            cell.groups.end())
          cell.groups.push_back(q);
      }
      spans[idx].push_back(z);
      int bit = 128 >> (z % 8);
      masks[z] = (payload[0][m] & bit ? 2 : 0) + (payload[1][m] & bit ? 1 : 0);
      pairval[z] = value(z, masks[z]);
      float y, u, v, e, eu, ev;
      scanf("%f%f%f%f%f%f", &y, &u, &v, &e, &eu, &ev);
      target[z] = {y, u, v};
    }
  }
}
void save(const char *to) {
  FILE *fp = fopen(to, "wb");
  assert(fp);
  for (int f = 0; f < 2; f++) {
    for (int i = 0; i < 8; i++)
      fputc(inks[f][i], fp);
    for (int z = 0; z < N; z++) {
      assert(pairval[z] == value(z, masks[z]));
      auto &c = cells[matrix[z]];
      int shift = 4 - 4 * f;
      payload[f][matrix[z]] =
          ((c.fg >> shift & 15) << 4) | (c.bg >> shift & 15);
      int bit = 128 >> (z % 8);
      auto &v = payload[f][bmp[z]];
      v = masks[z] & (2 >> f) ? v | bit : v & ~bit;
      int q = key[z];
      if (q >= 131072)
        continue;
      int s = 6 - 2 * (q % 4);
      auto &t = payload[f][q / 4];
      t = (t & ~(3 << s)) | ((groups[q].sel >> (2 - 2 * f) & 3) << s);
    }
    fwrite(payload[f], 1, 32768, fp);
  }
  fclose(fp);
}
// Also let a colour change reassign the pixels that use it. A single
// bitplane edit is unable to introduce a new shade into an unused slot.
// Rank possible ink pairs by their independent effects. Check the joint
// cost of every shortlisted move before modifying either field.
void recode(int idx, bool fore) {
  auto &cell = cells[idx];
  int &which = fore ? cell.fg : cell.bg;
  int size = spans[idx].size();
  assert(size <= 24);
  struct Option {
    int ink;
    float price;
  };
  Option top[6];
  float totals[256] = {};
  int other[24], keep[24];
  for (int i = 0; i < size; i++) {
    int z = spans[idx][i];
    auto &g = groups[key[z]];
    int b = selectBg(g, g.sel, cell.bg);
    int same = fore ? b : cell.fg;
    other[i] = same;
    int mask = fore ? 0 : ((g.sel >= 4 ? 240 : 0) | (g.sel % 4 ? 15 : 0));
    keep[i] = mask;
    float c[256], byB[16], byA[16];
    auto e = feature[pairval[z]], h = gradient[z] * 2;
    for (int p = 0; p < 256; p++) {
      auto d = feature[p] - e;
      c[p] = d.dot(h + d) + costHere[z][p] - costHere[z][pairval[z]];
    }
    for (int j = 0; j < 16; j++) {
      byA[j] = c[(mask & 240 ? b & 240 : j * 16) | (same & 15)];
      byB[j] = c[(same & 240) | (mask & 15 ? b & 15 : j)];
    }
    for (int a = 0; a < 16; a++) {
      float left = min(c[same], byA[a]);
      for (int j = 0; j < 16; j++) {
        int p = a * 16 + j;
        totals[p] += min(min(c[(p & ~mask) | (b & mask)], byB[j]), left);
      }
    }
  }
  for (auto &t : top)
    t = {which, 0};
  for (int p = 0; p < 256; p++) {
    if (totals[p] >= top[5].price)
      continue;
    int j = 5;
    while (j > 0 && totals[p] < top[j - 1].price) {
      top[j] = top[j - 1];
      j--;
    }
    top[j] = {p, totals[p]};
  }
  int bestMasks[24], chosen = which;
  Move best;
  for (auto t : top) {
    if (t.price >= 0)
      continue;
    Move step;
    int bits[24];
    for (int i = 0; i < size; i++) {
      int z = spans[idx][i];
      int f = fore ? t.ink : other[i],
          b = fore
                  ? other[i]
                  : (t.ink & ~keep[i]) |
                        (selectBg(groups[key[z]], groups[key[z]].sel, cell.bg) &
                         keep[i]);
      float price = 1e20;
      int selected = 0;
      for (int k = 0; k < 4; k++) {
        int p = pixel(f, b, k);
        Move trial = step;
        trial.add(z, p);
        if (trial.price < price) {
          price = trial.price;
          selected = k;
        }
      }
      bits[i] = selected;
      step.add(z, pixel(f, b, selected));
    }
    if (step.price < best.price - .01) {
      best = step;
      chosen = t.ink;
      copy_n(bits, size, bestMasks);
    }
  }
  if (best.count) {
    which = chosen;
    for (int i = 0; i < size; i++)
      masks[spans[idx][i]] = bestMasks[i];
    best.commit();
  }
}

int main(int argc, char **argv) {
  assert(argc >= 12);
  float spatial = atof(argv[3]), lum = atof(argv[4]), chroma = atof(argv[5]),
        density = atof(argv[6]), limit = atof(argv[7]), fee = atof(argv[8]),
        time = atof(argv[9]), tint = atof(argv[10]);
  int count = atoi(argv[11]);
  float cut = argc > 12 ? atof(argv[12]) : 0;
  float blue = argc > 13 ? atof(argv[13]) : 0,
        shadow = argc > 14 ? atof(argv[14]) : 0;
  // Optionally penalise synchronous swings along the same raster line.
  // The triangular kernels come from all overlapping 2- and 4-pixel spans.
  float horizontal = argc > 17 ? atof(argv[17]) : 0;
  for (int y = 0; y < 4; y++)
    for (int x = 0; x < 4; x++) {
      float g[] = {1, 2.f / 3, 1.f / 6, 0};
      float area = (4 - x) * (4 - y) / 16.f;
      float tight = max(0, 2 - x) * max(0, 2 - y) * .25f;
      float overlap = .45f * tight + .55f * area;
      if (y)
        overlap *= 1.f - horizontal;
      bool center = !x && !y;
      K[y][x] = {center ? 1 : spatial * g[x] * g[y],
                 center ? 1 : time * overlap, area};
    }
  Vec tintScale = {1, sqrtf(.34f * tint), sqrtf(.22f * tint)};
  auto tune = [&](Vec v) {
    return Vec{v.y, v.u * tintScale.u, v.v * tintScale.v};
  };
  for (int i = 0; i < 16; i++) {
    float r, g, b;
    scanf("%f%f%f", &r, &g, &b);
    float y = .299 * r + .587 * g + .114 * b;
    colors[i] = {y, r - y, b - y};
  }
  for (int p = 0; p < 256; p++) {
    scanf("%f", &gap[p]);
    auto a = colors[p / 16], b = colors[p % 16];
    auto d = a - b;
    float stain = (p % 17 ? 1.f : 0.f) + gap[p] / 45.f +
                  (fabsf(d.u) + fabsf(d.v)) / 230.f;
    feature[p] = {
        tune((a + b) * .5),
        {sqrtf(lum) * d.y, sqrtf(chroma) * d.u, sqrtf(chroma * .72f) * d.v},
        sqrtf(density) * stain};
    weights[p] = gap[p] > limit ? 1e8f
                                : (p % 17 ? fee : 0) +
                                      cut * powf(max(0.f, gap[p] - 53), 2);
    weights[p] += blue * powf(max(0.f, fabsf(d.y + d.v) - 84), 2);
    if (p % 17)
      weights[p] += shadow * powf(max(0.f, 123 - (a.y + b.y) * .5f), 2);
  }
  load(argv[1]);
  float masking = argc > 15 ? atof(argv[15]) : 0;
  for (int z = 0; z < N; z++) {
    float detail = 0, ws = 0;
    for (int i = -2; i <= 2; i++)
      for (int j = -2; j <= 2; j++) {
        if (z % W + i < 0 || z % W + i >= W || z / W + j < 0 || z / W + j >= H)
          continue;
        detail += sqrtf((target[z] - target[z + i + j * W]).norm());
        ws++;
      }
    sensitivity[z] = masking * (1.0f - 1.6f * min(1.0f, detail / (ws * 34)));
    for (int p = 0; p < 256; p++) {
      auto t = feature[p].pulse;
      costHere[z][p] =
          weights[p] + sensitivity[z] * (t.y * t.y + t.u * t.u + t.v * t.v +
                                         min(2000.f, weights[p]));
    }
  }
  mt19937 rng(1701);
  vector<int> dots;
  for (int z = 0; z < N; z++) {
    spreadError(z, feature[pairval[z]] - Error{tune(target[z]), {}, 0});
    dots.push_back(z);
  }
  float common = argc > 16 ? atof(argv[16]) : 0;
  float history[256] = {};
  for (int i = 0; i < count; i++) {
    // Tax widespread use of the same alternating pair. Estimate
    // area from prior passes and ramp the price to avoid oscillation.
    if (common) {
      int used[256] = {};
      for (int p : pairval) {
        used[p]++;
        used[p / 16 + (p % 16) * 16]++;
      }
      for (int p = 0; p < 256; p++) {
        if (p % 17 == 0)
          continue;
        auto t = feature[p].pulse;
        float gain = common * (t.y * t.y + t.u * t.u + t.v * t.v +
                               min(2000.f, weights[p]));
        float amount = used[p] / (180.f + used[p]);
        float change = .45f * (amount - history[p]);
        history[p] += change;
        extra[p] = gain * change;
      }
      for (int z = 0; z < N; z++)
        for (int p = 0; p < 256; p++)
          costHere[z][p] += extra[p];
    }
    visitOrder(dots, rng);
    for (int z : dots)
      tweakBits(z);
    visitOrder(ids, rng);
    for (int k : ids) {
      phase(k);
      recolor(k, i % 2);
      recolor(k, !(i % 2));
      if (i % 2 == 0) {
        recode(k, i % 4);
        recode(k, !(i % 4));
      }
    }
    visitOrder(tiles, rng);
    for (int q : tiles)
      reSprite(q);
    for (int z : dots) {
      if (z % W > 0)
        tweakBits(z, z - 1);
      if (z >= W)
        tweakBits(z, z - W);
    }
  }
  save(argv[2]);
}
