#pragma once
#include "Meter.h"
#include <complex>

struct Snapshot {
  long long start = -1;
  double rate = 0, time = 0;
  int role = 0;
  Stats stats{-120, -120, 0};
  std::array<double, 5> bands{};
  std::array<float, Frame::N / 2> power{};
  std::array<std::complex<float>, Frame::N / 2> mid{};
  double level(int k) const { return db(std::sqrt(power[k]) * 2 / Frame::N); }
};
inline bool aligned(const Snapshot &a, const Snapshot &b) {
  return a.start >= 0 && a.start == b.start && a.rate == b.rate && a.rate > 0;
}
inline double overlap(const Snapshot &a, const Snapshot &b, int k) {
  return std::min(a.level(k), b.level(k));
}
inline double phaseAt(const Snapshot &a, const Snapshot &b, int k) {
  if (!aligned(a, b) ||
      std::min(std::abs(a.mid[k]), std::abs(b.mid[k])) < 0.001f * Frame::N / 2)
    return NAN;
  return std::arg(a.mid[k] * std::conj(b.mid[k])) * 180.0 / 3.141592653589793;
}
