#pragma once
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>
using namespace std;
constexpr int W = 296, H = 200, N = W * H;
struct Vec {
  float y, u, v;
  Vec operator+(Vec q) const { return {y + q.y, u + q.u, v + q.v}; }
  Vec operator-(Vec q) const { return {y - q.y, u - q.u, v - q.v}; }
  Vec operator*(float s) const { return {y * s, u * s, v * s}; }
  float norm() const { return y * y + .28f * (u * u + .64f * v * v); }
};
struct Cell {
  int fg = 0, bg = 0;
  vector<int> groups;
};
struct Group {
  int strip = 0, sel = 0;
  vector<int> loc;
};
Cell cells[32768];
Group groups[160000];
vector<int> ids;
int matrix[N], bmp[N], key[N], pairval[N], masks[N];
Vec colors[16], target[N];

float gap[256];
int inks[2][8] = {{0, 11, 14, 10, 7, 8, 10, 14}, {0, 11, 14, 10, 7, 8, 10, 14}};
int under(int strip, int field, int selector) {
  return inks[field][selector == 2 ? strip + 2 : selector == 1 ? 0 : 1];
}
int selectBg(const Group &g, int s, int bg) {
  return (s >= 4 ? 16 * under(g.strip, 0, s / 4) : bg & 240) |
         (s % 4 ? under(g.strip, 1, s % 4) : bg & 15);
}
