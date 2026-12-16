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
};

inline double db(double amp) { return 20 * std::log10(std::max(1e-6, amp)); }
struct Stats {
  double peak, rms, corr;
};
inline Stats analyse(const Frame &f) {
  double l2 = 0, r2 = 0, lr = 0, peak = 0;
  for (int i = 0; i < Frame::N; ++i) {
    double l = f.l[i], r = f.r[i];
    l2 += l * l;
    r2 += r * r;
    lr += l * r;
    peak = std::max({peak, std::abs(l), std::abs(r)});
  }
  return {db(peak), db(std::sqrt((l2 + r2) / (2 * Frame::N))),
          l2 * r2 > 1e-24 ? std::clamp(lr / std::sqrt(l2 * r2), -1., 1.) : 0.};
}
