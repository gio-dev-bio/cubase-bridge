using namespace juce;
class BalancePanel final : public AudioProcessorEditor, private Timer {
  Monitor &owner;
  Reading r;
  Stats stats{-120, -120, 0};
  bool live = false;
  TextButton learn{"Learn reference"}, reset{"Reset meters"};
  Slider tolerance;
  const Colour mint{0xff65eac6}, gold{0xffffbb64}, red{0xffff887e},
      white{0xffedf4f8}, dim{0xffa4b4bf}, grid{0xff33404a};
  String advice;
  int tick = 0;
  void timerCallback() override {
    {
      std::lock_guard<std::mutex> l(guard);
      r = owner.reading;
      stats = owner.current;
      live = owner.updated > 0 &&
             Time::getMillisecondCounterHiRes() - owner.updated < 1400;
    }
    {
      std::lock_guard<std::mutex> l(owner.target.mutex);
      r.learning = owner.target.learning;
      r.learned = owner.target.learned;
      r.target = owner.target.saved;
      r.progress = owner.target.seconds / 10;
    }
    learn.setButtonText(r.learning
                            ? "Cancel  " + String(int(100 * r.progress)) + "%"
                        : r.learned ? "Replace reference"
                                    : "Learn reference");
    if (++tick % 8 == 0) {
      auto file = File::getSpecialLocation(File::userHomeDirectory)
                      .getChildFile("Library/Application Support/CubaseBridge")
                      .getChildFile(owner.id + ".txt");
      advice = file.getSize() < 4096 ? file.loadFileAsString() : String();
    }
    repaint();
  }

public:
  explicit BalancePanel(Monitor &m) : AudioProcessorEditor(m), owner(m) {
    setSize(880, 650);
    addAndMakeVisible(learn);
    learn.setBounds(560, 20, 164, 34);
    learn.onClick = [this] {
      owner.target.capture(!r.learning);
      timerCallback();
    };
    addAndMakeVisible(reset);
    reset.setBounds(733, 20, 127, 34);
    reset.onClick = [this] { owner.target.reset = true; };
    addAndMakeVisible(tolerance);
    tolerance.setRange(1, 9, .5);
    tolerance.setValue(owner.target.tolerance.load());
    tolerance.setSliderStyle(Slider::LinearHorizontal);
    tolerance.setTextBoxStyle(Slider::TextBoxRight, true, 70, 26);
    tolerance.setTextValueSuffix(" dB");
    tolerance.setColour(Slider::trackColourId, mint);
    tolerance.setBounds(655, 79, 205, 28);
    tolerance.onValueChange = [this] {
      owner.target.tolerance = float(tolerance.getValue());
    };
    timerCallback();
    startTimerHz(8);
  }
  void paint(Graphics &g) override {
    auto label = [&](String text, int x, int y, int w, int size,
                     Colour colour) {
      g.setColour(colour);
      g.setFont(FontOptions(float(size)));
      g.drawText(text, x, y, w, size + 7, Justification::centredLeft);
    };
    g.fillAll(Colour(0xff10161c));
    label("Cubase Balance", 22, 17, 260, 28, white);
    label(live ? "MASTER   /   LIVE" : "MASTER   /   IDLE", 291, 24, 200, 15,
          live ? mint : dim);
    label("Relative energy   /   3 s smoothing", 24, 81, 331, 17, white);
    label(r.learned ? "Reference range" : "No reference", 362, 81, 160, 16,
          gold);
    label("Tolerance", 565, 81, 90, 16, dim);
    auto y = [](double v) { return 128 + int(std::clamp(-v, 0., 60.) * 3.4); };
    for (int j = 0; j <= 60; j += 12) {
      g.setColour(grid);
      g.drawHorizontalLine(y(-j), 63, 856);
      label(String(-j), 20, y(-j) - 11, 40, 14, dim);
    }
    StringArray hz{"20",    "40",   "80", "160", "320", "640",
                   "1.25k", "2.5k", "5k", "10k", "20k"};
    bool active = live && stats.rms > -60;
    double tol = owner.target.tolerance.load(), worst = 0;
    int index = -1;
    for (int j = 0; j < 10; j++) {
      int x = 65 + 78 * j;
      double delta = r.tone[j] - r.target[j];
      if (r.learned && r.target[j] > -60) {
        int a = y(r.target[j] + tol), b = y(r.target[j] - tol);
        g.setColour(gold.withAlpha(.22f));
        g.fillRect(x, a, 76, b - a);
        g.setColour(gold);
        g.drawHorizontalLine(y(r.target[j]), x, x + 76);
        if (std::abs(delta) > tol && std::abs(delta) > std::abs(worst)) {
          worst = delta;
          index = j;
        }
      }
      if (active) {
        auto col = r.learned && r.target[j] > -60 && std::abs(delta) > tol
                       ? gold
                       : mint;
        g.setColour(col.withAlpha(.66f));
        g.fillRoundedRectangle(float(x + 19), float(y(r.tone[j])), 38.f,
                               float(333 - y(r.tone[j])), 4.f);
        label(String(r.tone[j], 1), x + 14, 364, 63, 15, col);
      }
      label(hz[j], x - 9, 340, 50, 13, dim);
    }
    label("20k", 831, 340, 41, 13, dim);
    label("Hz", 19, 340, 32, 13, dim);
    label("dB", 19, 364, 35, 13, dim);
    StringArray names{"LUFS M",   "LUFS S",   "LUFS I",
                      "Max dBTP", "Crest dB", "Sub L/R"};
    double values[] = {r.m,  r.s,     r.i,
                       r.tp, r.crest, r.hasSub ? r.subCorr : -120.};
    for (int j = 0; j < 6; j++) {
      label(names[j], 23 + 141 * j, 402, 137, 15, dim);
      label(values[j] <= -120 ? "--" : String(values[j], j == 5 ? 2 : 1),
            23 + 141 * j, 425, 135, 25, j == 3 && r.tp >= 0 ? red : white);
    }
    StringArray notices;
    if (r.gaps)
      notices.add("Dropped frames: " + String(int(r.gaps)) +
                  ". Reset and replay.");
    if (r.tp >= 0)
      notices.add("Peak at or above 0 dBTP.");
    if (active && r.hasSub && r.subCorr < 0)
      notices.add("Check sub in mono.");
    if (active && stats.corr < 0)
      notices.add("Negative stereo correlation.");
    if (r.learning)
      notices.add("Learning from 10 s of active audio.");
    else if (!r.learned)
      notices.add(
          "Play a reference through this insert and click Learn reference.");
    else if (active && index >= 0)
      notices.add(hz[index] + "-" + hz[index + 1] + " Hz: " + String(worst, 1) +
                  " dB vs reference.");
    else if (active)
      notices.add("Measured bands inside tolerance.");
    else
      notices.add("Waiting for audio.");
    g.setColour(Colour(0xff1a252e));
    g.fillRoundedRectangle(20, 471, 840, 62, 8);
    g.setColour(gold);
    g.setFont(FontOptions(16.f));
    g.drawFittedText(notices.joinIntoString("   "), 34, 475, 808, 54,
                     Justification::centredLeft, 3);
    label("MCP   /   " + owner.id.substring(0, 6), 24, 544, 400, 14, mint);
    g.setColour(white);
    g.setFont(FontOptions(15.f));
    g.drawFittedText(advice.isEmpty() ? "No mix note received." : advice, 24,
                     566, 832, 78, Justification::topLeft, 6);
  }
};
juce::AudioProcessorEditor *Monitor::createEditor() {
  return new BalancePanel(*this);
}
