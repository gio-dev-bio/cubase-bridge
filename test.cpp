#include "Compare.h"
#include "Meter.h"
#include <cassert>
#include <iostream>
int main() {
  Frame f;
  assert(analyse(f).peak == -120 && analyse(f).corr == 0);
  for (int i = 0; i < Frame::N; i++)
    f.l[i] = f.r[i] = .5 * std::sin(i * 6.283185307179586 / 64);
  auto a = analyse(f);
  ScopeTrace trace;
  trace.capture(f);
  for (auto p : trace.dots)
    assert(p.x == 0 && std::abs(p.y) <= .5f);
  assert(std::abs(a.peak + 6.0206) < .001 && std::abs(a.rms + 9.0309) < .001 &&
         a.corr > .99999);
  for (auto &x : f.r)
    x = -x;
  assert(analyse(f).corr < -.99999);
  assert(a.stereo && a.sidePct < .001 && a.monoLoss < .001);
  trace.capture(f);
  for (auto p : trace.dots)
    assert(p.y == 0 && std::abs(p.x) <= .5f);
  auto inverted = analyse(f);
  assert(inverted.sidePct > 99.99 && inverted.monoLoss > 119);
  f.r.fill(0);
  trace.capture(f);
  for (auto p : trace.dots)
    assert(p.x == -p.y);
  auto left = analyse(f);
  assert(!left.paired && left.rightDb < -119 && left.sidePct == 50);
  assert(std::abs(left.monoLoss - 3.0103) < .001);
  f.channels = 1;
  assert(!analyse(f).stereo && !analyse(Frame{}).stereo);
  assert(analyse(Frame{}).silent && !analyse(f).silent);
  assert(std::abs(analyse(f).rms - a.rms) < .001);
  Snapshot x, y;
  x.rate = y.rate = 44100;
  x.start = y.start = 8192;
  x.mid[9] = {100, 0};
  y.mid[9] = {0, 100};
  assert(std::abs(phaseAt(x, y, 9) + 90) < .001);
  assert(std::isnan(phaseAt(x, y, 7)));
  x.power[9] = 400;
  y.power[9] = 100;
  assert(overlap(x, y, 9) == y.level(9));
  auto dx = compact(x), dy = compact(y);
  assert(phaseAt(dx, dy, 9) == phaseAt(x, y, 9));
  assert(overlap(dx, dy, 9) == overlap(x, y, 9));
  assert(std::isnan(phaseAt(dx, dy, 512)));
  y.start++;
  assert(!aligned(x, y) && std::isnan(phaseAt(x, y, 9)));
  std::cout << "DSP OK\n";
}
