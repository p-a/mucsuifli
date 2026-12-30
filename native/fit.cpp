// Jointly choose two foreground inks, two background inks and two independent
// four-pixel sprite selectors. Bitmap bits can use any of the four pairings.
#include "field.hpp"
Vec pal[256], residual[N], flicker[256];
float coverage[N], crowd;
float penalty[256], cost[N][256], temporal, spread;
float four(int z, int fg, int bg) {
  auto v = cost[z];
  return min(min(v[fg], v[bg]),
             min(v[(fg & 240) | (bg & 15)], v[(bg & 240) | (fg & 15)]));
}
void paint(int start) {
  auto &c = cells[matrix[start]];
  auto &g = groups[key[start]];
  int f = c.fg, b = selectBg(g, g.sel, c.bg);
  int ab[4] = {b, (b & 240) | (f & 15), (f & 240) | (b & 15), f};
  for (int z = start; z < start + 4; z++) {
    int best = 0;
    for (int j = 1; j < 4; j++)
      if (cost[z][ab[j]] < cost[z][ab[best]])
        best = j;
    masks[z] = best;
    pairval[z] = ab[best];
    residual[z] = pal[pairval[z]] - target[z];
  }
}
void prices(int z, Vec target0, Vec motion) {
  for (int i = 0; i < 256; i++) {
    auto f = flicker[i];
    cost[z][i] =
        (pal[i] - target0).norm() + penalty[i] +
        (i % 17 != 0 ? coverage[z] * (.45f + fabsf(f.y) * .025f) : 0.f) +
        temporal *
            (f.y * motion.y + .012f * f.u * motion.u + .008f * f.v * motion.v);
  }
}
void bias(int z) {
  Vec e{}, u{};
  for (int dy = -2; dy <= 2; dy++)
    for (int dx = -2; dx <= 2; dx++) {
      if ((dx == 0 && dy == 0) || z % W + dx < 0 || z % W + dx >= W ||
          z / W + dy < 0 || z / W + dy >= H)
        continue;
      int p = z + dy * W + dx;
      float wt[] = {1, .63, .18};
      e = e + residual[p] * (wt[abs(dx)] * wt[abs(dy)]);
      u = u + flicker[pairval[p]] * ((4 - abs(dx)) * (4 - abs(dy)) / 16.f);
    }
  prices(z, target[z] - e * spread, u);
}
struct Table {
  float v[256], a[16], b[16], extra[16];
};
void fit(int index, int pass) {
  auto &cell = cells[index];
  const int n = cell.groups.size();
  assert(n <= 8);
  Table tab[8];
  // Any two matrix cells that need the same sprite bits must agree on
  // the selector. Include the other cells' costs in the local search.
  for (int i = 0; i < n; i++) {
    auto &g = groups[cell.groups[i]];
    auto &t = tab[i];
    fill_n(t.extra, 16, 0.f);
    for (int z : g.loc) {
      if (matrix[z] == index) {
        if (pass)
          for (int j = z; j < z + 4; j++)
            bias(j);
      } else if (pass) {
        auto &other = cells[matrix[z]];
        for (int s = 0; s < 16; s++) {
          int b = selectBg(g, s, other.bg);
          for (int j = z; j < z + 4; j++)
            t.extra[s] += four(j, other.fg, b);
        }
      }
    }
  }
  float best = 1e30;
  int F = 0, B = 0;
  // Solids and all useful mixtures are foreground candidates. A high
  // contrast pair may still be useful if only its cross terms are used.
  for (int f = 0; f < 256; f++) {
    if (penalty[f] > 1e5 && f != cell.fg && (f >> 4) != (cell.fg >> 4) &&
        (f & 15) != (cell.fg & 15))
      continue;
    float sums[256] = {};
    for (int i = 0; i < n; i++) {
      auto &t = tab[i];
      int k = cell.groups[i];
      auto &g = groups[k];
      fill_n(t.v, 256, 0.f);
      for (int z : g.loc)
        if (matrix[z] == index) {
          for (int j = z; j < z + 4; j++) {
            auto current = cost[j];
            float byB[16];
            for (int b = 0; b < 16; b++)
              byB[b] = min(current[f], current[(f & 240) | b]);
            for (int p = 0; p < 256; p += 16) {
              float a = current[p + (f & 15)];
              for (int b = 0; b < 16; b++)
                t.v[p + b] += min(min(a, byB[b]), current[p + b]);
            }
          }
        }
      if (k >= 131072) {
        for (int p = 0; p < 256; p++)
          sums[p] += t.v[p];
        continue;
      }
      // Collapse the sixteen selector combinations to four cases:
      // no replacement, only A, only B, or both fields replaced.
      float alt = 1e30;
      for (int a = 1; a < 4; a++)
        for (int b = 1; b < 4; b++)
          alt = min(alt, t.v[selectBg(g, 4 * a + b, 0)] + t.extra[4 * a + b]);
      for (int p = 0; p < 16; p++) {
        t.a[p] = alt;
        t.b[p] = alt;
        for (int s = 1; s < 4; s++) {
          t.a[p] = min(t.a[p], t.v[p * 16 + under(g.strip, 1, s)] + t.extra[s]);
          t.b[p] =
              min(t.b[p], t.v[p + 16 * under(g.strip, 0, s)] + t.extra[4 * s]);
        }
      }
      for (int a = 0; a < 16; a++)
        for (int b = 0; b < 16; b++) {
          int p = 16 * a + b;
          sums[p] += min(t.v[p] + t.extra[0], min(t.a[a], t.b[b]));
        }
    }
    for (int b = 0; b < 256; b++)
      if (sums[b] < best) {
        best = sums[b];
        F = f;
        B = b;
      }
  }
  cell.fg = F;
  cell.bg = B;
  for (int i = 0; i < n; i++) {
    int k = cell.groups[i];
    auto &g = groups[k];
    float lowest = 1e30;
    for (int s = 0; s < (k >= 131072 ? 1 : 16); s++) {
      float total = tab[i].extra[s];
      int b = selectBg(g, s, B);
      for (int z : g.loc)
        if (matrix[z] == index)
          for (int j = z; j < z + 4; j++)
            total += four(j, F, b);
      if (total < lowest) {
        lowest = total;
        g.sel = s;
      }
    }
    for (int z : g.loc)
      paint(z);
  }
}
int main(int argc, char **argv) {
  assert(argc >= 10);
  float surcharge = argc > 11 ? atof(argv[11]) : 0;
  float blue = argc > 12 ? atof(argv[12]) : 0;
  float lum = atof(argv[1]), chrom = atof(argv[2]), maxY = atof(argv[3]),
        maxRGB = atof(argv[4]);
  float dither = atof(argv[5]);
  temporal = atof(argv[6]);
  spread = atof(argv[7]);
  int passes = atoi(argv[8]);
  if (argc >= 11)
    assert(string(argv[10]).size() == 16);
  crowd = argc > 13 ? atof(argv[13]) : 0;
  if (argc >= 11)
    for (int f = 0; f < 2; f++)
      for (int i = 0; i < 8; i++) {
        char c = argv[10][f * 8 + i];
        inks[f][i] = c <= '9' ? c - '0' : c - 'a' + 10;
      }
  Vec rgb[16];
  for (int i = 0; i < 16; i++) {
    float r, g, b;
    scanf("%f%f%f", &r, &g, &b);
    float y = .299 * r + .587 * g + .114 * b;
    colors[i] = {y, r - y, b - y};
    rgb[i] = {r, g, b};
  }
  for (int p = 0; p < 256; p++) {
    scanf("%f", &gap[p]);
    Vec a = colors[p / 16], b = colors[p % 16];
    pal[p] = (a + b) * .5;
    flicker[p] = a - b;
    auto d = rgb[p / 16] - rgb[p % 16];
    float rgb2 = d.y * d.y + d.u * d.u + d.v * d.v;
    penalty[p] =
        gap[p] > maxY || rgb2 > maxRGB * maxRGB
            ? 1e8
            : lum * gap[p] * gap[p] + chrom * rgb2 +
                  (p % 17 ? surcharge : 0.f) +
                  blue * max(0.f, fabsf(d.v) - 85) * max(0.f, fabsf(d.v) - 85);
  }
  for (int start = 0; start < N; start += 8) {
    int cell, byte, group;
    scanf("%d%d%d", &cell, &byte, &group);
    auto &c = cells[cell];
    if (c.groups.empty())
      ids.push_back(cell);
    for (int z = start; z < start + 8; z++) {
      matrix[z] = cell;
      bmp[z] = byte;
      key[z] = group < 0 ? 131072 + z / 4 : group + (z % 8) / 4;
      if (z % 4 == 0) {
        auto &g = groups[key[z]];
        g.strip = (z % W) / 48;
        g.loc.push_back(z);
        if (find(c.groups.begin(), c.groups.end(), key[z]) == c.groups.end())
          c.groups.push_back(key[z]);
      }
      float y, u, v, e, eu, ev;
      scanf("%f%f%f%f%f%f", &y, &u, &v, &e, &eu, &ev);
      target[z] = {y + dither * e * (y < 72 ? 1.38f : .86f) / 8,
                   u + eu * dither * .09f, v + ev * dither * .1215f};
      prices(z, target[z], {});
    }
  }
  for (int it = 0; it < passes; it++) {
    if (it && crowd > 0)
      for (int z = 0; z < N; z++) {
        float sum = 0;
        for (int dy = -2; dy <= 2; dy++)
          for (int dx = -3; dx <= 3; dx++) {
            int p = z + dy * W + dx;
            if (p < 0 || p >= N || z % W + dx < 0 || z % W + dx >= W || p == z)
              continue;
            int k = pairval[p];
            if (k % 17)
              sum += .45f + .55f * min(2.f, gap[k] / 30.f);
          }
        coverage[z] = .54f * coverage[z] + .46f * crowd * sum / 24.f;
      }
    for (int i : ids)
      fit(i, it);
    reverse(ids.begin(), ids.end());
  }
  FILE *file = fopen(argv[9], "wb");
  if (!file) return 1;
  for (int phase = 0; phase < 2; phase++) {
    unsigned char data[32768]{};
    for (int i = 0; i < 8; i++)
      fputc(inks[phase][i], file);
    for (int z = 0; z < N; z++) {
      int c = matrix[z], k = key[z], shift = 4 - 4 * phase;
      data[c] =
          ((cells[c].fg >> shift & 15) << 4) | (cells[c].bg >> shift & 15);
      if (masks[z] & (2 >> phase))
        data[bmp[z]] |= 128 >> (z % 8);
      if (k < 131072)
        data[k / 4] |= ((groups[k].sel >> (2 - 2 * phase)) & 3)
                       << (6 - 2 * (k % 4));
    }
    fwrite(data, 1, 32768, file);
  }
  fclose(file);
  return 0;
}
