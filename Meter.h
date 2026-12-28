#pragma once
#include <algorithm>
#include <array>
#include <cmath>

struct Frame {
  static constexpr int N = 8192;
  std::array<float, N> l{}, r{};
  double rate = 0;
  long long start = -1;
  int role = 0, channels = 2;
  unsigned seq = 0;
  bool cycling=false;
  unsigned long long mixWord=0;
};

struct ScopeTrace {
  struct Dot { float x, y; };
  std::array<Dot, 512> dots{};
  void capture(const Frame &f) {
    unsigned seed = f.seq;
    for (int i = 0; i < 512; ++i) {
      seed = seed * 1664525u + 1013904223u;
      const int j = i * 16 + int(seed >> 28);
      const float l = f.l[j], r = f.r[j];
      dots[i] = {0.5f * (r - l), 0.5f * (l + r)};
    }
  }
};

inline double db(double amp) { return 20 * std::log10(std::max(1e-6, amp)); }
struct Stats {
  double peak, rms, corr;
  bool stereo = false, paired = false, silent = false;
  double sidePct = 0, rightDb = 0, monoLoss = 0;
};
inline Stats analyse(const Frame &f) {
  double l2 = 0, r2 = 0, lr = 0, peak = 0;
  for (int i = 0; i < Frame::N; ++i) {
    double l = f.l[i], r = f.channels == 1 ? l : f.r[i];
    l2 += l * l;
    r2 += r * r;
    lr += l * r;
    peak = std::max({peak, std::abs(l), std::abs(r)});
  }
  Stats s{db(peak), db(std::sqrt((l2 + r2) / (2 * Frame::N))),
          l2 * r2 > 1e-24 ? std::clamp(lr / std::sqrt(l2 * r2), -1., 1.) : 0.};
  s.silent = peak == 0;
  if (f.channels == 2 && s.rms > -60) {
    s.stereo = true;
    double sum = l2 + r2;
    s.paired = std::min(l2, r2) > sum * 1e-8;
    s.sidePct = 100 * std::clamp(.5 - lr / sum, 0., 1.);
    s.monoLoss = -db(std::sqrt(std::clamp(.5 + lr / sum, 0., 1.)));
    s.rightDb = db(std::sqrt(r2 / sum)) - db(std::sqrt(l2 / sum));
  }
  return s;
}

