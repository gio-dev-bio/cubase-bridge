#pragma once
#include "Meter.h"
#include <complex>

template <int Bins> struct SpectrumFrame {
  long long start = -1;
  double rate = 0, time = 0;
  int role = 0;
  Stats stats{-120, -120, 0};
  std::array<double, 5> bands{};
  std::array<float, Bins> power{};
  std::array<std::complex<float>, 512> mid{};
  double level(int k) const { return db(std::sqrt(power[k]) * 2 / Frame::N); }
};
using Snapshot = SpectrumFrame<Frame::N / 2>;
using DisplayFrame = SpectrumFrame<512>;
inline DisplayFrame compact(const Snapshot &s) {
  DisplayFrame d;
  d.start = s.start;
  d.rate = s.rate;
  d.time = s.time;
  d.role = s.role;
  d.stats = s.stats;
  d.bands = s.bands;
  d.mid = s.mid;
  std::copy_n(s.power.begin(), d.power.size(), d.power.begin());
  return d;
}
template <typename T> inline bool aligned(const T &a, const T &b) {
  return a.start >= 0 && a.start == b.start && a.rate == b.rate && a.rate > 0;
}
template <typename T> inline double overlap(const T &a, const T &b, int k) {
  return std::min(a.level(k), b.level(k));
}
template <typename T> inline double phaseAt(const T &a, const T &b, int k) {
  if (k < 0 || k >= int(a.mid.size()) || !aligned(a, b) ||
      std::min(std::abs(a.mid[k]), std::abs(b.mid[k])) < 0.001f * Frame::N / 2)
    return NAN;
  return std::arg(a.mid[k] * std::conj(b.mid[k])) * 180.0 / 3.141592653589793;
}
