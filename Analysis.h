#pragma once
#include "Compare.h"
#include <atomic>
#include <ebur128.h>
#include <mutex>
#include <shared_mutex>
inline std::shared_mutex loudnessLock;

using Profile = std::array<double, 10>;
constexpr int edges[] = {20,   40,   80,   160,   320,  640,
                         1250, 2500, 5000, 10000, 20000};
inline int bandIndex(double hz) {
  if (hz < edges[0] || hz >= edges[10])
    return -1;
  return int(std::upper_bound(edges, edges + 11, hz) - edges) - 1;
}
inline Profile relativeDb(Profile p){
  double total=0;
  for(double x:p) total+=x;
  for(double &x:p) x=db(std::sqrt(x/std::max(total,1.e-30)));
  return p;
}
struct Reading {
  bool tonalReady=false;
  Profile limits{};
  double imbalanceSeconds = 0, lossSeconds = 0;
  Profile deviationSeconds{};
  Profile tone{}, target{};
  double progress = 0, m = -120, s = -120, i = -120, tp = -120, crest = 0,
         onset = 0, pitch = 0, subCorr = 0;
  bool learned = false, learning = false, hasSub = false;
  unsigned gaps = 0;
};
struct Target {
  std::mutex mutex;
  Profile saved{}, sum{}, overrides{};
  std::atomic<bool> loopAverage{false},legacy{false};
  double seconds = 0;
  bool learned = false, learning = false;
  std::atomic<float> tolerance{3.f};
  std::atomic<bool> reset{false};
  void capture(bool enable) {
    std::lock_guard<std::mutex> l(mutex);
    learning = enable;
    seconds = 0;
    sum = {};
  }
  void update(Reading &r, double dt, bool active,const Profile &energy) {
    std::lock_guard<std::mutex> l(mutex);
    if (learning && active) {
      seconds += dt;
      for (int j = 0; j < 10; j++)
        sum[j] += dt * energy[j];
      if (seconds >= 10) {
        saved = relativeDb(sum);
        legacy=false;
        learned = true;
        learning = false;
      }
    }
    for(int j=0;j<10;++j)
      r.limits[j]=overrides[j]>0 ? overrides[j] : tolerance.load();
    r.learned = learned && !legacy.load();
    r.learning = learning;
    r.progress = seconds / 10;
    r.target = saved;
  }
};
struct Analysis {
  ebur128_state *state = nullptr;
  long long next = -1;
  unsigned seq = 0, gaps = 0;
  double elapsed = 0, prev = -120;
  Profile avg{}, duration{}, lastTarget{};
  Profile lastLimits{};
  bool averaging=false;
  double lastRate=0;
  double smooth = 0, imbalance = 0, loss = 0;
  int direction = 0;
  std::array<float, 2 * Frame::N> samples{};
  ~Analysis() {
    if (state)
      ebur128_destroy(&state);
  }
  void process(const Frame &f, const Snapshot &snap, Reading &r,
               Target &target, const Profile *measured=nullptr, bool cycle=false) {
    constexpr int N = Frame::N;
    double dt = N / f.rate;
    bool reset = target.reset.exchange(false);
    if (reset)
      gaps = 0;
    if (state && f.seq != seq)
      ++gaps;
    bool mode=target.loopAverage.load();
    bool wrap=cycle && mode && next>f.start && f.start>=0 && f.seq==seq;
    if(reset || mode!=averaging || lastRate!=f.rate || f.seq!=seq ||
                 (next!=f.start && !wrap)) { avg={}; smooth=0; duration={}; }
    averaging=mode;
    lastRate=f.rate;
    if (!state || next != f.start || seq != f.seq || reset) {
      std::unique_lock<std::shared_mutex> exclusive(loudnessLock);
      if (state)
        ebur128_destroy(&state);
      state = ebur128_init(f.channels, (unsigned long)f.rate,
                           EBUR128_MODE_I | EBUR128_MODE_S |
                               EBUR128_MODE_TRUE_PEAK | EBUR128_MODE_HISTOGRAM);
      elapsed = 0;

      imbalance = loss = 0;
      direction = 0;
      prev = -120;
    }
    next = f.start < 0 ? -1 : f.start + N;
    seq = f.seq + 1;
    r.gaps = gaps;
    const auto &st = snap.stats;
    int bias = !st.stereo ? 0 : st.rightDb > 3 ? 1 : st.rightDb < -3 ? -1 : 0;
    imbalance = bias ? (bias == direction ? imbalance : 0.) + dt : 0.;
    direction = bias;
    loss = st.stereo && st.monoLoss > 6 ? loss + dt : 0.;
    r.imbalanceSeconds = imbalance;
    r.lossSeconds = loss;
    r.crest = snap.stats.peak - snap.stats.rms;
    for (int k = 0; k < N; k++) {
      samples[f.channels * k] = f.l[k];
      if (f.channels == 2)
        samples[2 * k + 1] = f.r[k];
    }
    for (int k = 0; k < N; k += 128) {
      double power = 0;
      for (int j = k; j < k + 128; j++)
        power += f.channels == 1 ? 2 * f.l[j] * f.l[j]
                                 : f.l[j] * f.l[j] + f.r[j] * f.r[j];
      double level = db(std::sqrt(power / 256));
      if (level > -50 && (elapsed > 0 || k > 0))
        r.onset = std::max(r.onset, level - std::max(-90., prev));
      prev = level;
    }
    std::shared_lock<std::shared_mutex> access(loudnessLock);
    if (state && !ebur128_add_frames_float(state, samples.data(), N)) {
      elapsed += dt;
      double v = 0;
      if (elapsed >= .4 && !ebur128_loudness_momentary(state, &v) &&
          std::isfinite(v))
        r.m = v;
      if (elapsed >= 3 && !ebur128_loudness_shortterm(state, &v) &&
          std::isfinite(v))
        r.s = v;
      if (elapsed >= .4 && !ebur128_loudness_global(state, &v) &&
          std::isfinite(v))
        r.i = v;
      for (int j = 0; j < f.channels; j++)
        if (!ebur128_true_peak(state, j, &v))
          r.tp = std::max(r.tp, db(v));
    }
    access.unlock();
    Profile power{};
    double total = 0, best = 0;
    for (int k = 1; !snap.stats.silent && k < N / 2; k++) {
      double hz = k * f.rate / N;
      if (hz >= 20000)
        break;
      if (hz < 20)
        continue;
      int band = bandIndex(hz);
      double p = snap.power[k];
      power[band] += p;
      total += p;
      if (hz >= 30 && hz <= 500 && k + 1 < N / 2 && p > best &&
          p > snap.power[k - 1] && p >= snap.power[k + 1]) {
        best = p;
        double l = snap.level(k - 1), c = snap.level(k), h = snap.level(k + 1);
        r.pitch =
            (k + std::clamp(.5 * (l - h) / std::min(-.0001, l + h - 2 * c), -.5,
                            .5)) *
            f.rate / N;
      }
    }
    if (best < .12 * total || snap.stats.rms < -55)
      r.pitch = 0;
    if(measured) power=*measured;
    double amount=0;
    for(auto x:power) amount+=x;
    bool active = amount>0 && (measured || snap.stats.rms > -60);
    double alpha=mode ? 1. : std::exp(-dt/3.);
    if(active) {
      smooth+=dt;
      for(int j=0;j<10;++j) avg[j]=alpha*avg[j]+power[j];
    }
    r.tonalReady=smooth>0;
    target.update(r,dt,active,power);
    r.tone=relativeDb(avg);
    if(r.target!=lastTarget || r.limits!=lastLimits) duration={};
    lastLimits=r.limits;
    lastTarget = r.target;
    for (int j = 0; j < 10; ++j) {
      double delta = r.tone[j] - r.target[j];
      if (!active || !r.learned || r.learning || r.target[j] <= -60 ||
          std::abs(delta) <= r.limits[j])
        duration[j] = 0;
      else
        duration[j] = std::copysign(
            (duration[j] * delta > 0 ? std::abs(duration[j]) : 0) + dt, delta);
      r.deviationSeconds[j] = std::abs(duration[j]);
    }
  }
};

