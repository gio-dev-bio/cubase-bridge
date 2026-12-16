#include "Analysis.h"
#include <cassert>
#include <cmath>

int main() {
  assert(bandIndex(20) == 0 && bandIndex(40) == 1 && bandIndex(19999) == 9 &&
         bandIndex(20000) == -1);
  Analysis analyzer;
  Target target;
  Frame frame;
  Snapshot spectrum;
  frame.rate = spectrum.rate = 48000;
  frame.start = 0;
  spectrum.power[10] = 1;
  for (int k = 0; k < Frame::N; ++k)
    frame.l[k] = frame.r[k] =
        0.5f * std::sin(2 * 3.141592653589793 * 170 * k / Frame::N);
  spectrum.stats = analyse(frame);
  target.capture(true);
  for (int n = 0; n < 65; ++n) {
    Reading r;
    analyzer.process(frame, spectrum, r, target);
    assert(r.tp > -6.2 && r.tp < -5.8);
    if (n > 20)
      assert(r.s > -8 && r.s < -5 && r.i > -8 && r.i < -5);
    assert(r.gaps == 0);
    frame.start += Frame::N;
    ++frame.seq;
  }
  assert(target.learned && std::abs(target.saved[1]) < 0.01);
  spectrum.power[10] = 0;
  spectrum.power[30] = 1;
  for (int n = 0; n < 40; ++n) {
    Reading r;
    analyzer.process(frame, spectrum, r, target);
    if (n == 39)
      assert(r.deviationSeconds[1] >= 3);
    frame.start += Frame::N;
    ++frame.seq;
  }
  for (int k = 0; k < Frame::N; ++k)
    frame.r[k] = -.5f * frame.l[k];
  spectrum.stats = analyse(frame);
  for (int n = 0; n < 18; ++n) {
    Reading r;
    analyzer.process(frame, spectrum, r, target);
    assert((r.imbalanceSeconds >= 3) == (n == 17));
    assert((r.lossSeconds >= 3) == (n == 17));
    frame.start += Frame::N;
    ++frame.seq;
  }
  frame.seq++;
  Reading dropped;
  analyzer.process(frame, spectrum, dropped, target);
  assert(dropped.imbalanceSeconds < .2 && dropped.lossSeconds < .2);
  assert(dropped.gaps == 1 && dropped.s == -120 && dropped.learned);
}
