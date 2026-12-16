#include "Compare.h"
#include <deque>
#include <juce_audio_processors/juce_audio_processors.h>
#include <juce_dsp/juce_dsp.h>
#include <map>
#include <mutex>
namespace {
using namespace juce;
struct Stream {
  String name;
  std::deque<std::shared_ptr<const Snapshot>> frames;
};
std::mutex guard;
std::map<String, Stream> streams;
} // namespace

class Monitor final : public juce::AudioProcessor, private juce::Thread {
  friend class MonitorPanel;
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
    streams.erase(id);
  }
  bool isBusesLayoutSupported(const BusesLayout &b) const override {
    auto s = b.getMainInputChannelSet();
    return s == b.getMainOutputChannelSet() &&
           (s == juce::AudioChannelSet::stereo() ||
            s == juce::AudioChannelSet::mono());
  }
  void prepareToPlay(double, int) override {
    stopThread(-1);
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
        std::copy_n(b.getReadPointer(b.getNumChannels() - 1, off), n,
                    f.r.data() + pos);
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
    while (!threadShouldExit()) {
      int i, n, j, m;
      queue.prepareToRead(1, i, n, j, m);
      if (!n) {
        wait(12);
        continue;
      }
      auto &f = frames[i];
      auto s = analyse(f);
      auto view = std::make_shared<Snapshot>();
      view->stats = s;
      view->rate = f.rate;
      view->role = f.role;
      view->start = f.start;
      view->time = juce::Time::getMillisecondCounterHiRes();
      std::array<float, 2 * N> buf{};
      std::array<double, 5> bands{};
      for (auto *ch : {&f.l, &f.r}) {
        std::copy_n(ch->data(), N, buf.data());
        window.multiplyWithWindowingTable(buf.data(), N);
        fft.performRealOnlyForwardTransform(buf.data(), true);
        for (int k = 1; k < N / 2; k++) {
          std::complex<float> c(buf[2 * k], buf[2 * k + 1]);
          view->mid[k] += 0.5f * c;
          view->power[k] += 0.5f * std::norm(c);
          double hz = k * f.rate / N;
          if (hz < 20 || hz >= 20000)
            continue;
          bands[hz < 60     ? 0
                : hz < 120  ? 1
                : hz < 300  ? 2
                : hz < 4000 ? 3
                            : 4] += std::norm(c);
        }
      }
      auto *obj = new juce::DynamicObject();
      juce::var msg(obj);
      obj->setProperty("id", id);
      obj->setProperty("bus", roles[f.role]);
      obj->setProperty("seq", int(f.seq));
      obj->setProperty("rate", f.rate);
      obj->setProperty("peak", s.peak);
      obj->setProperty("rms", s.rms);
      obj->setProperty("corr", s.corr);
      juce::Array<juce::var> energy;
      for (double v : bands)
        energy.add(db(std::sqrt(v / 1.5) / N));
      obj->setProperty("bands", juce::var(energy));
      for (int j = 0; j < 5; ++j)
        view->bands[j] = db(std::sqrt(bands[j] / 1.5) / N);
      queue.finishedRead(1);
      {
        std::lock_guard<std::mutex> lock(guard);
        auto &stream = streams[id];
        stream.name = roles[view->role] + "  " + id.substring(0, 6);
        if (!stream.frames.empty() &&
            (stream.frames.front()->role != view->role ||
             (view->start >= 0 && view->start <= stream.frames.front()->start)))
          stream.frames.clear();
        stream.frames.push_front(view);
        if (stream.frames.size() > 8)
          stream.frames.pop_back();
      }
      auto packet = juce::JSON::toString(msg, true, 5);
      socket.write("127.0.0.1", 48761, packet.toRawUTF8(),
                   int(packet.getNumBytesAsUTF8()));
    }
  }
  void getStateInformation(juce::MemoryBlock &b) override {
    juce::MemoryOutputStream(b, false).writeInt(role->getIndex());
  }
  void setStateInformation(const void *p, int n) override {
    if (n == 4)
      *role = juce::jlimit(0, roles.size() - 1,
                           juce::MemoryInputStream(p, 4, false).readInt());
  }
  bool hasEditor() const override { return true; }
  juce::AudioProcessorEditor *createEditor() override;
  const juce::String getName() const override { return "Cubase Monitor"; }
  double getTailLengthSeconds() const override { return 0; }
  bool acceptsMidi() const override { return false; }
  bool producesMidi() const override { return false; }
  int getNumPrograms() override { return 1; }
  int getCurrentProgram() override { return 0; }
  void setCurrentProgram(int) override {}
  const juce::String getProgramName(int) override { return {}; }
  void changeProgramName(int, const juce::String &) override {}
};
#include "Panel.h"
juce::AudioProcessor *JUCE_CALLTYPE createPluginFilter() {
  return new Monitor();
}
