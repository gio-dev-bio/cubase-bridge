#include "Analysis.h"
#include "MixDSP.h"
#include <deque>
#include <juce_audio_processors/juce_audio_processors.h>
#include <juce_dsp/juce_dsp.h>
#include <map>
#include <mutex>
namespace {
using namespace juce;
struct Stream {
  String name;
  std::deque<std::shared_ptr<const DisplayFrame>> frames;
};
std::mutex guard;
std::map<String, Stream> streams;
unsigned streamRevision = 0;
} // namespace

class Monitor final : public juce::AudioProcessor, private juce::Thread {
  friend class MonitorPanel;
  friend class BalancePanel;
#if CB_MASTER
  std::atomic<bool> scopeEnabled{false};
  ScopeTrace scope;
  bool scopeReady = false;
#endif
  MixDSP mix;
  Target target;
  Reading reading;
  Stats current{-120, -120, 0};
  double updated = 0;
  long long expected = -1;
  const juce::StringArray roles{"Mix",   "Kick",  "Bass", "Drums",
                                "Music", "Voice", "FX"};
  juce::AudioParameterChoice *role;
  juce::AbstractFifo queue{5};
  std::array<Frame, 5> frames;
  unsigned seq = 0;
  int pos = 0, slot = -1;
  const juce::String id = juce::Uuid().toString();

public:
  Monitor()
      : AudioProcessor(
            BusesProperties()
                .withInput("In", juce::AudioChannelSet::stereo(), true)
                .withOutput("Out", juce::AudioChannelSet::stereo(), true)),
        Thread("cubase-bridge meters") {
    addParameter(role = new juce::AudioParameterChoice(
                     juce::ParameterID{"role", 1}, "Bus", roles, 0));
  }
  ~Monitor() override {
    stopThread(-1);
    std::lock_guard<std::mutex> lock(guard);
    if (streams.erase(id))
      ++streamRevision;
  }
  bool isBusesLayoutSupported(const BusesLayout &b) const override {
    auto s = b.getMainInputChannelSet();
    return s == b.getMainOutputChannelSet() &&
           (s == juce::AudioChannelSet::stereo() ||
            s == juce::AudioChannelSet::mono());
  }
  void prepareToPlay(double, int) override {
    stopThread(-1);
    mix.prepare(getSampleRate());
    queue.reset();
    pos = 0;
    slot = -1;
    expected = -1;
    startThread();
  }
  void releaseResources() override { stopThread(-1); }
  void processBlock(juce::AudioBuffer<float> &b, juce::MidiBuffer &) override {
    if (!b.getNumChannels())
      return;
#if !CB_MASTER
    juce::ScopedNoDenormals noDenormals;
    mix.process(b.getArrayOfWritePointers(),b.getNumChannels(),b.getNumSamples());
#endif
    long long start = -1;
    if (auto *ph = getPlayHead())
      if (auto info = ph->getPosition())
        if (info->getIsPlaying())
          if (auto t = info->getTimeInSamples())
            start = *t;
    if (start != expected) {
      pos = 0;
      slot = -1;
    }
    expected = start < 0 ? -1 : start + b.getNumSamples();
    int skip = start >= 0 && pos == 0
                   ? int((Frame::N - start % Frame::N) % Frame::N)
                   : 0;
    for (int off = skip; off < b.getNumSamples();) {
      if (pos == 0) {
        int count, second, rest;
        queue.prepareToWrite(1, slot, count, second, rest);
        if (!count)
          slot = -1;
      }
      int n = std::min(Frame::N - pos, b.getNumSamples() - off);
      if (slot >= 0) {
        auto &f = frames[slot];
        if (pos == 0)
          f.start = start < 0 ? -1 : start + off;
        std::copy_n(b.getReadPointer(0, off), n, f.l.data() + pos);
        if (b.getNumChannels() == 2)
          std::copy_n(b.getReadPointer(1, off), n, f.r.data() + pos);
        f.channels = b.getNumChannels();
        f.rate = getSampleRate();
        f.role = role->getIndex();
        f.seq = seq;
      }
      pos += n;
      off += n;
      if (pos == Frame::N) {
        if (slot >= 0)
          queue.finishedWrite(1);
        ++seq;
        pos = 0;
      }
    }
  }
  void run() override {
    juce::DatagramSocket socket(false);
    juce::dsp::FFT fft(13);
    constexpr int N = Frame::N;
    juce::dsp::WindowingFunction<float> window(
        N, juce::dsp::WindowingFunction<float>::hann);
    Analysis analysis;
    std::array<float, 2 * N> buf{};
    std::array<std::complex<float>, N/2> leftBins{};
    Snapshot storage;
    auto *view = &storage;
    juce::String silentPayload;
#if CB_MASTER
    ScopeTrace trace;
#endif
#if !CB_MASTER
    auto path = juce::File::getSpecialLocation(juce::File::userHomeDirectory)
        .getChildFile("Library/Application Support/CubaseBridge").getChildFile(id+".mix");
#endif
    int pollMs = 40;
    while (!threadShouldExit()) {
      int i, n, j, m;
      queue.prepareToRead(1, i, n, j, m);
      if (!n) {
        wait(pollMs);
        continue;
      }
      auto &f = frames[i];
      auto s = analyse(f);
      pollMs = std::clamp(int(200.0 * N / f.rate), 4, 40);
      view->power.fill(0);
      view->mid.fill({});
      view->stats = s;
      view->rate = f.rate;
      view->role = f.role;
      view->start = f.start;
      view->time = juce::Time::getMillisecondCounterHiRes();
      std::array<double, 5> bands{};
      std::array<double,10> mp{},sp{};
      double ll = 0, rr = 0, lr = 0;
      for (int channel = 0; !s.silent && channel < f.channels; ++channel) {
        const auto *ch = channel == 0 ? &f.l : &f.r;
        const float weight = f.channels == 1 ? 1.f : .5f;
        std::copy_n(ch->data(), N, buf.data());
        window.multiplyWithWindowingTable(buf.data(), N);
        fft.performRealOnlyForwardTransform(buf.data(), true);
        for (int k = 1; k < N / 2; k++) {
          std::complex<float> c(buf[2 * k], buf[2 * k + 1]);
          const double hz = k * f.rate / N;
          const float power = std::norm(c);
          if (hz >= 20 && hz < 120 && k < int(view->mid.size())) {
            if (ch == &f.l)
              ll += power;
            else {
              rr += power;
              lr += 2 * std::real(view->mid[k] * std::conj(c));
            }
          }
          if (k < int(view->mid.size()))
            view->mid[k] += weight * c;
          if(channel==0)leftBins[k]=c;
          const auto band=bandIndex(hz);
          if(band>=0 && channel==f.channels-1){
            auto midPower=double(std::norm((leftBins[k]+c)*.5f));
            mp[band]+=midPower;
            sp[band]+=double(std::norm((leftBins[k]-c)*.5f));
          }
          view->power[k] += weight * power;
          if (hz < 20 || hz >= 20000)
            continue;
          bands[hz < 60     ? 0
                : hz < 120  ? 1
                : hz < 300  ? 2
                : hz < 4000 ? 3
                            : 4] += f.channels == 1 ? 2 * power : power;
        }
      }
      Reading data;
      analysis.process(f, *view, data, target);
      if (f.channels == 2 && std::min(ll, rr) > 1e-8 * (ll + rr) && (ll + rr) > 1e-6 * N * N) {
        data.hasSub = true;
        data.subCorr = lr / std::sqrt(ll * rr);
      }
      auto *obj = new juce::DynamicObject();
      juce::var msg(obj);
      obj->setProperty("id", id);
      juce::Array<juce::var> midDb,sideDb;
      for(int band=0;band<10;band++){
        midDb.add(db(std::sqrt(mp[band]*2/1.5)/N));
        sideDb.add(db(std::sqrt(sp[band]*2/1.5)/N));
      }
      obj->setProperty("mid_db",juce::var(midDb));
      obj->setProperty("side_db",juce::var(sideDb));
      obj->setProperty("channels",f.channels);
#if CB_MASTER
      obj->setProperty("bus", "Master");
      if (s.stereo) {
        obj->setProperty("side_pct", s.sidePct);
        obj->setProperty("right_minus_left_db", s.rightDb);
        obj->setProperty("mono_loss_db", s.monoLoss);
        obj->setProperty("imbalance_s", data.imbalanceSeconds);
        obj->setProperty("mono_loss_s", data.lossSeconds);
      }
#else
      obj->setProperty("bus", roles[f.role]);
      obj->setProperty("mix_word", juce::int64(mix.applied.load()));
      if(path.existsAsFile() && path.getSize()<=96){
        auto cmd = juce::StringArray::fromTokens(path.loadFileAsString().trim()," ","");
        if(cmd.size()==4 && cmd[0]==roles[f.role] && f.role==role->getIndex()
           && cmd[1].getLargeIntValue()>=juce::Time::currentTimeMillis()){
          const auto v=cmd[3].getLargeIntValue();
          auto previous=MixDSP::Word(cmd[2].getLargeIntValue());
          if(v>=0 && v<562949953421312LL && MixDSP::valid(MixDSP::Word(v)))
            mix.target.compare_exchange_strong(previous,MixDSP::Word(v));
        }
        path.deleteFile();
      }
#endif
      obj->setProperty("start", juce::String(f.start));
      obj->setProperty("lufs_m", data.m);
      obj->setProperty("lufs_s", data.s);
      obj->setProperty("lufs_i", data.i);
      obj->setProperty("true_peak", data.tp);
      obj->setProperty("crest", data.crest);
      obj->setProperty("rise", data.onset);
      obj->setProperty("dominant_hz", data.pitch);
      obj->setProperty("gaps", int(data.gaps));
      if (data.hasSub)
        obj->setProperty("sub_corr", data.subCorr);
      juce::Array<juce::var> curve, reference;
      curve.ensureStorageAllocated(10);
      for (auto x : data.tone)
        curve.add(x);
      obj->setProperty("tone", juce::var(curve));
      if (data.learned) {
        reference.ensureStorageAllocated(10);
        for (auto x : data.target)
          reference.add(x);
        obj->setProperty("target", juce::var(reference));
        juce::Array<juce::var> durations;
        durations.ensureStorageAllocated(10);
        for (auto seconds : data.deviationSeconds)
          durations.add(seconds);
        obj->setProperty("outside_s", juce::var(durations));
        obj->setProperty("tolerance", double(target.tolerance.load()));
      }
      if (s.silent && silentPayload.isNotEmpty()) {
        obj->setProperty("fft", silentPayload);
      } else {
        std::array<unsigned char, N / 2 + 256> raw{};
        for (int k = 0; k < N / 2; k++)
          raw[k] = static_cast<unsigned char>(
              std::clamp(std::round(2 * (view->level(k) + 116)), 0., 255.));
        for (int k = 0; k < 256; k++)
          raw[N / 2 + k] =
              std::abs(view->mid[k]) < .001 * N / 2
                  ? 255
                  : static_cast<unsigned char>(
                        std::clamp(std::round(127 + 127 * std::arg(view->mid[k]) /
                                                        3.14159265359),
                                   0., 254.));
        auto payload = juce::Base64::toBase64(raw.data(), raw.size());
        if (s.silent)
          silentPayload = payload;
        obj->setProperty("fft", payload);
      }
      obj->setProperty("seq", int(f.seq));
      obj->setProperty("rate", f.rate);
      obj->setProperty("peak", s.peak);
      obj->setProperty("rms", s.rms);
      obj->setProperty("corr", s.corr);
      juce::Array<juce::var> energy;
      energy.ensureStorageAllocated(5);
      for (int j = 0; j < 5; ++j) {
        view->bands[j] = db(std::sqrt(bands[j] / 1.5) / N);
        energy.add(view->bands[j]);
      }
      obj->setProperty("bands", juce::var(energy));
#if CB_MASTER
      const bool capture = s.stereo && scopeEnabled.load(std::memory_order_relaxed);
      if (capture)
        trace.capture(f);
#else
      auto display = std::make_shared<DisplayFrame>(compact(*view));
#endif
      queue.finishedRead(1);
      {
        std::lock_guard<std::mutex> lock(guard);
        reading = data;
        current = s;
        updated = view->time;
#if CB_MASTER
        scopeReady = capture;
        if (capture)
          scope = trace;
#else
        auto &stream = streams[id];
        if (stream.frames.empty() || stream.frames.front()->role != view->role) {
          stream.name = roles[view->role] + "  " + id.substring(0, 6);
          ++streamRevision;
        }
        if (!stream.frames.empty() &&
            (stream.frames.front()->role != view->role ||
             (view->start >= 0 && view->start <= stream.frames.front()->start)))
          stream.frames.clear();
        stream.frames.push_front(std::move(display));
        if (stream.frames.size() > 8)
          stream.frames.pop_back();
#endif
      }
      auto packet = juce::JSON::toString(msg, true, 5);
      socket.write("127.0.0.1", 48761, packet.toRawUTF8(),
                   int(packet.getNumBytesAsUTF8()));
    }
  }
  void getStateInformation(juce::MemoryBlock &b) override {
    juce::MemoryOutputStream out(b, false);
    out.writeInt(role->getIndex());
#if !CB_MASTER
    out.writeInt64(juce::int64(mix.target.load()));
#endif
#if CB_MASTER
    std::lock_guard<std::mutex> l(target.mutex);
    out.writeBool(target.learned);
    out.writeFloat(target.tolerance.load());
    for (double x : target.saved)
      out.writeDouble(x);
#endif
  }
  void setStateInformation(const void *p, int n) override {
#if CB_MASTER
    if (n == 89) {
      juce::MemoryInputStream in(p, 89, false);
      in.readInt();
      std::lock_guard<std::mutex> l(target.mutex);
      target.learning = false;
      target.learned = in.readBool();
      target.tolerance = juce::jlimit(1.f, 9.f, in.readFloat());
      for (auto &x : target.saved)
        x = juce::jlimit(-120., 0., in.readDouble());
    }
#endif
#if !CB_MASTER
    if (n==4 || n==12){
      juce::MemoryInputStream in(p,size_t(n),false);
      *role=juce::jlimit(0,roles.size()-1,in.readInt());
      auto v=n==12?MixDSP::Word(in.readInt64()):0u;
      mix.target.store(MixDSP::valid(v)?v:0u);
      return;
    }
#endif
    if (n == 4)
      *role = juce::jlimit(0, roles.size() - 1,
                           juce::MemoryInputStream(p, 4, false).readInt());
  }
  bool hasEditor() const override { return true; }
  juce::AudioProcessorEditor *createEditor() override;
  const juce::String getName() const override { return JucePlugin_Name; }
  double getTailLengthSeconds() const override { return 0; }
  bool acceptsMidi() const override { return false; }
  bool producesMidi() const override { return false; }
  int getNumPrograms() override { return 1; }
  int getCurrentProgram() override { return 0; }
  void setCurrentProgram(int) override {}
  const juce::String getProgramName(int) override { return {}; }
  void changeProgramName(int, const juce::String &) override {}
};
#if CB_MASTER
#include "BalancePanel.h"
#else
#include "Panel.h"
#endif
juce::AudioProcessor *JUCE_CALLTYPE createPluginFilter() {
  return new Monitor();
}
