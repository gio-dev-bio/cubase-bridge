#include "Reference.h"
using namespace juce;
class BalancePanel final : public AudioProcessorEditor, private Timer {
  Monitor &owner;
  Reading r;
  Stats stats{-120, -120, 0};
  bool live = false;
  TextButton learn{"Learn reference"}, reset{"Reset meters"};
  Slider tolerance;
  TextEditor fromSec,toSec;
  ComboBox selected;
  ToggleButton average{"Loop average"}, curveMode{"Curve"};
  double currentTolerance() {
    int b=selected.getSelectedId()-2;
    std::lock_guard<std::mutex> l(owner.target.mutex);
    return b>=0 && owner.target.overrides[b]>0 ? owner.target.overrides[b] :
           double(owner.target.tolerance.load());
  }
  TextButton scopeButton{"Vectorscope"};
  ScopeTrace trace;
  double stamp = -1;
  bool hasTrace = false;

  void drawScope(Graphics &g) {
    auto text = [&](String s, int x, int y, int w, Colour c) {
      g.setColour(c);
      g.setFont(FontOptions(15.f));
      g.drawText(s, x, y, w, 22, Justification::centredLeft);
    };
    g.setColour(Colour(0xff16232a));
    g.fillRoundedRectangle(20, 118, 840, 267, 9);
    g.setColour(grid);
    for (float radius : {55.f, 110.f})
      g.drawEllipse(230 - radius, 252 - radius, 2 * radius, 2 * radius, 1.f);
    g.drawHorizontalLine(252, 110, 350);
    g.drawVerticalLine(230, 133, 371);
    g.drawLine(152, 174, 308, 330);
    g.drawLine(152, 330, 308, 174);
    text("L", 133, 155, 22, dim);
    text("R", 318, 155, 22, dim);
    text("M", 208, 122, 22, mint);
    text("S", 355, 241, 22, gold);
    text("MID / SIDE     ·     AUTO SCALE", 420, 142, 390, mint);
    text("Vertical    /    common signal", 420, 181, 390, white);
    text("Horizontal    /    opposite polarity", 420, 207, 390, white);
    text("Diagonal    /    left or right emphasis", 420, 233, 390, white);
    text("L/R correlation", 420, 280, 300, dim);
    g.setColour(grid);
    g.fillRoundedRectangle(420, 313, 380, 5, 2);
    text("-1", 420, 327, 40, gold);
    text("0", 606, 327, 30, dim);
    text("+1", 780, 327, 40, mint);
    if (!hasTrace) {
      text("Waiting for active stereo audio", 420, 353, 400, gold);
      return;
    }
    if (stats.paired) {
      g.setColour(stats.corr < 0 ? gold : mint);
      g.fillRect(608 + int(190 * stats.corr), 308, 4, 15);
    }
    const float gain = 110.f / std::pow(10.f, float(stats.peak) / 20.f);
    g.setColour(mint.withAlpha(.65f));
    for (auto dot : trace.dots)
      g.fillRect(229.f + dot.x * gain, 251.f - dot.y * gain, 2.f, 2.f);
  }
  TextButton loadFile{"Load WAV / AIFF"}, deltaView{"Show delta"};
  std::unique_ptr<FileChooser> chooser;
  std::unique_ptr<ReferenceReader> reader;
  String importStatus;
  bool pending = false;
  void choose() {
    if (pending || r.learning)
      return;
    chooser = std::make_unique<FileChooser>("Choose reference audio", File{},
                                            "*.wav;*.wave;*.aif;*.aiff");
    auto safe = Component::SafePointer<BalancePanel>(this);
    chooser->launchAsync(
        FileBrowserComponent::openMode | FileBrowserComponent::canSelectFiles,
        [safe](const FileChooser &fc) {
          if (safe == nullptr || !fc.getResult().existsAsFile() ||
              safe->r.learning || safe->pending)
            return;
          safe->reader = std::make_unique<ReferenceReader>();
          safe->reader->from=safe->fromSec.getText().getDoubleValue();
          safe->reader->to=safe->toSec.getText().getDoubleValue();
          safe->reader->source = fc.getResult();
          safe->pending = safe->reader->startThread();
          if (!safe->pending)
            safe->importStatus = "Unable to start reference analysis.";
        });
  }
  const Colour mint{0xff65eac6}, gold{0xffffbb64}, red{0xffff887e},
      white{0xffedf4f8}, dim{0xffa4b4bf}, grid{0xff33404a};
  String advice;
  int tick = 0;
  void timerCallback() override {
    const bool finished = pending && reader->done.load();
    const auto oldAdvice = advice;
    const auto oldStamp = stamp;
    const bool oldLive = live, oldLearning = r.learning, oldLearned = r.learned;
    const auto oldTolerance = tolerance.getValue();
    if (finished) {
      pending = false;
      importStatus = reader->error;
      if (importStatus.isEmpty()) {
        {
          std::lock_guard<std::mutex> l(owner.target.mutex);
          owner.target.saved = reader->result;
          owner.target.legacy=false;
          owner.target.learned = true;
          owner.target.learning = false;
        }
        importStatus = "File profile loaded. Audio stays local.";
        owner.updateHostDisplay(
            AudioProcessor::ChangeDetails().withNonParameterStateChanged(true));
      }
      reader.reset();
    }
    {
      std::lock_guard<std::mutex> l(guard);
      stamp = owner.updated;
      hasTrace = scopeButton.getToggleState() && owner.scopeReady;
      if (hasTrace && stamp != oldStamp)
        trace = owner.scope;
      r = owner.reading;
      stats = owner.current;
      live = owner.updated > 0 &&
             Time::getMillisecondCounterHiRes() - owner.updated < 1400;
    }
    {
      std::lock_guard<std::mutex> l(owner.target.mutex);
      r.learning = owner.target.learning;
      r.learned = owner.target.learned && !owner.target.legacy.load();
      r.target = owner.target.saved;
      r.progress = owner.target.seconds / 10;
    }
    hasTrace = hasTrace && live && stats.stereo;
    if (oldLearning && !r.learning && r.learned)
      owner.updateHostDisplay(
          AudioProcessor::ChangeDetails().withNonParameterStateChanged(true));
    learn.setEnabled(!pending);
    loadFile.setEnabled(!pending && !r.learning);
    loadFile.setButtonText(pending ? "Reading " +
                                         String(reader->progress.load()) + "%"
                                   : "Load WAV / AIFF");
    deltaView.setEnabled(r.learned);
    if (!tolerance.isMouseButtonDown())
      tolerance.setValue(currentTolerance(), dontSendNotification);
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
    if (finished || oldAdvice != advice || oldStamp != stamp || live != oldLive ||
        oldLearning != r.learning || oldLearned != r.learned ||
        oldTolerance != tolerance.getValue())
      repaint();
  }

public:
  ~BalancePanel() override {
    stopTimer();
    owner.scopeEnabled.store(false, std::memory_order_relaxed);
  }
  explicit BalancePanel(Monitor &m) : AudioProcessorEditor(m), owner(m) {
    setOpaque(true);
    setSize(880, 792);
    addAndMakeVisible(average);
    average.setBounds(20,748,145,30);
    average.setToggleState(owner.target.loopAverage.load(),dontSendNotification);
    average.onClick=[this] {
      owner.target.loopAverage=average.getToggleState();
      owner.updateHostDisplay(AudioProcessor::ChangeDetails().withNonParameterStateChanged(true));
    };
    addAndMakeVisible(curveMode);
    curveMode.setBounds(170,748,85,30);
    curveMode.setToggleState(true,dontSendNotification);
    curveMode.onClick=[this]{ repaint(); };
    for(auto *box:{&fromSec,&toSec}) {
      addAndMakeVisible(*box);
      box->setInputRestrictions(8,"0123456789.");
    }
    fromSec.setBounds(424,748,76,30);
    toSec.setBounds(553,748,76,30);
    fromSec.setTextToShowWhenEmpty("0",dim);
    toSec.setTextToShowWhenEmpty("End",dim);
    addAndMakeVisible(selected);
    selected.setBounds(701,748,159,30);
    selected.addItem("All bands",1);
    for(int i=0;i<10;++i)
      selected.addItem(String(edges[i])+" - "+String(edges[i+1])+" Hz",i+2);
    selected.setSelectedId(1,dontSendNotification);
    selected.onChange=[this]{tolerance.setValue(currentTolerance(),dontSendNotification);};
    addAndMakeVisible(scopeButton);
    scopeButton.setBounds(244, 78, 144, 28);
    scopeButton.setClickingTogglesState(true);
    scopeButton.onClick = [this] {
      const bool enabled = scopeButton.getToggleState();
      scopeButton.setButtonText(enabled ? "Tonal balance" : "Vectorscope");
      deltaView.setVisible(!enabled);
      hasTrace = false;
      {
        std::lock_guard<std::mutex> l(guard);
        owner.scopeReady = false;
      }
      owner.scopeEnabled.store(enabled, std::memory_order_relaxed);
      repaint();
    };
    addAndMakeVisible(loadFile);
    loadFile.setBounds(398, 20, 154, 34);
    loadFile.onClick = [this] { choose(); };
    addAndMakeVisible(deltaView);
    deltaView.setBounds(403, 78, 132, 28);
    deltaView.setClickingTogglesState(true);
    deltaView.onClick = [this] {
      deltaView.setButtonText(deltaView.getToggleState() ? "Show energy"
                                                         : "Show delta");
      repaint();
    };
    addAndMakeVisible(learn);
    learn.setBounds(560, 20, 164, 34);
    learn.onClick = [this] {
      importStatus.clear();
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
      {
        std::lock_guard<std::mutex> l(owner.target.mutex);
        int b=selected.getSelectedId()-2;
        if(b<0) {
          owner.target.tolerance=float(tolerance.getValue());
          owner.target.overrides={};
        } else owner.target.overrides[b]=tolerance.getValue();
      }
      repaint();
      owner.updateHostDisplay(
          AudioProcessor::ChangeDetails().withNonParameterStateChanged(true));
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
    label("File range (s)   From",261,751,161,15,dim);
    label("To",516,751,32,15,dim);
    label("Limit",649,751,51,15,dim);
    label("Cubase Balance", 22, 17, 260, 28, white);
    label(live ? "MASTER  /  LIVE" : "MASTER  /  IDLE", 255, 24, 140, 15,
          live ? mint : dim);
    bool deltaMode = r.learned && deltaView.getToggleState();
    const bool showScope = scopeButton.getToggleState();
    label(showScope ? "Stereo vectorscope"
                    : deltaMode ? "Delta vs reference" : average.getToggleState() ? "Energy / average" : "Relative energy   /   3 s",
          24, 81, 215, 17, white);
    if (showScope)
      label(r.learned ? "Reference on" : "No reference", 405, 81, 145, 15, gold);
    label("Tolerance", 565, 81, 90, 16, dim);
    auto y = [deltaMode](double v) {
      return deltaMode ? 230 - int(std::clamp(v, -12., 12.) * 8.5)
                       : 128 + int(std::clamp(-v, 0., 60.) * 3.4);
    };
    if (!showScope) {
      for (int j = deltaMode ? -12 : 0; j <= (deltaMode ? 12 : 60);
           j += deltaMode ? 6 : 12) {
        g.setColour(grid);
        g.drawHorizontalLine(y(-j), 63, 856);
        label(String(-j), 20, y(-j) - 11, 40, 14, dim);
      }
    }
    StringArray hz{"20",    "40",   "80", "160", "320", "640",
                   "1.25k", "2.5k", "5k", "10k", "20k"};
    bool active = live && stats.rms > -60 && r.tonalReady;
    double worst=0;
    Profile limits;
    {
      std::lock_guard<std::mutex> l(owner.target.mutex);
      limits=owner.target.overrides;
      for(auto &v:limits) if(v==0) v=owner.target.tolerance.load();
    }
    bool lines=curveMode.getToggleState() && !showScope;
    if(lines) {
      auto plot=[&](int j,int mode) {
        if(mode==2) return float(y(deltaMode?r.tone[j]-r.target[j]:r.tone[j]));
        return float(y((deltaMode?0.:r.target[j])+mode*limits[j]));
      };
      auto draw=[&](int mode,Colour colour) {
        juce::Path line;
        line.startNewSubPath(103.f,plot(0,mode));
        for(int i=1;i<10;++i) line.lineTo(103.f+78.f*i,plot(i,mode));
        g.setColour(colour);
        g.strokePath(line,PathStrokeType(2.f));
      };
      if(r.learned) {
        juce::Path zone;
        zone.startNewSubPath(103.f,plot(0,1));
        for(int i=1;i<10;++i) zone.lineTo(103.f+78.f*i,plot(i,1));
        for(int i=9;i>=0;--i) zone.lineTo(103.f+78.f*i,plot(i,-1));
        zone.closeSubPath();
        g.setColour(mint.withAlpha(.16f)); g.fillPath(zone);
        draw(0,mint);
      }
      if(active) draw(2,white);
    }
    int index = -1;
    for (int j = 0; j < 10; j++) {
      double tol=limits[j];
      int x = 65 + 78 * j;
      double delta = r.tone[j] - r.target[j];
      if (r.learned && r.target[j] > -60) {
        double center = deltaMode ? 0 : r.target[j];
        int a = y(center + tol), b = y(center - tol);
        if (!showScope && !lines) {
          g.setColour(gold.withAlpha(.22f));
          g.fillRect(x, a, 76, b - a);
          g.setColour(gold);
          g.drawHorizontalLine(y(center), x, x + 76);
        }
        if (std::abs(delta) > tol && std::abs(delta) > std::abs(worst)) {
          worst = delta;
          index = j;
        }
      }
      if (showScope)
        continue;
      if (active && (!deltaMode || r.target[j] > -60)) {
        bool outside = r.learned && r.target[j] > -60 && std::abs(delta) > tol;
        auto col = outside ? (r.deviationSeconds[j] >= 3 ? red : gold) : mint;
        double value = deltaMode ? delta : r.tone[j];
        int base = deltaMode ? y(0) : 333, end = y(value);
        g.setColour(col.withAlpha(.75f));
        if(lines) g.fillEllipse(float(x+35),float(end-3),6.f,6.f);
        else g.fillRoundedRectangle(float(x + 19), float(std::min(base, end)), 38.f,
                               float(std::max(2, std::abs(base - end))), 3.f);
        label((deltaMode && value > 0 ? String("+") : String()) +
                  String(value, 1),
              x + 11, 364, 67, 15, col);
      }
      label(hz[j], x - 9, 340, 50, 13, dim);
    }
    if (showScope) {
      drawScope(g);
    } else {
      label("20k", 831, 340, 41, 13, dim);
      label("Hz", 19, 340, 32, 13, dim);
      label("dB", 19, 364, 35, 13, dim);
    }
    StringArray names{"LUFS M",   "LUFS S",   "LUFS I",
                      "Max dBTP", "Crest dB", "Sub L/R"};
    double values[] = {r.m,  r.s,     r.i,
                       r.tp, r.crest, active && r.hasSub ? r.subCorr : -120.};
    for (int j = 0; j < 6; j++) {
      label(names[j], 23 + 141 * j, 402, 137, 15, dim);
      label(values[j] <= -120 ? "--" : String(values[j], j == 5 ? 2 : 1),
            23 + 141 * j, 425, 135, 25, j == 3 && r.tp >= 0 ? red : white);
    }
    const bool stereo = active && stats.stereo;
    g.setColour(Colour(0xff16232a));
    g.fillRoundedRectangle(20, 470, 840, 88, 8);
    auto meter = [&](int x, String title, String value, double seconds) {
      label(title, x, 479, 188, 15, dim);
      label(stereo ? value : String("--"), x, 506, 188, 23,
            !stereo ? dim : seconds >= 3 ? red : seconds > 0 ? gold : mint);
    };
    meter(34, "L/R correlation", stats.paired ? String(stats.corr, 2) : String("--"),
          stats.paired && stats.corr < 0 ? 1. : 0.);
    meter(246, "Side energy", String(stats.sidePct, 1) + " %", 0);
    String bias = std::abs(stats.rightDb) < .05 ? String("Centre")
                  : String(stats.rightDb > 0 ? "R  " : "L  ") +
                    String(std::abs(stats.rightDb), 1) + " dB";
    meter(454, "Channel balance", bias, r.imbalanceSeconds);
    meter(666, "Mono loss", String(stats.monoLoss, 1) + " dB", r.lossSeconds);
    StringArray notices;
    if (stereo && r.lossSeconds >= 3)
      notices.add("Sustained mono loss. Check phase and wideners.");
    if (stereo && r.imbalanceSeconds >= 3)
      notices.add("Persistent L/R imbalance. Check panning.");
    if (!importStatus.isEmpty())
      notices.add(importStatus);
    if (r.gaps)
      notices.add("Dropped frames: " + String(int(r.gaps)) +
                  ". Reset and replay.");
    if (r.tp >= 0)
      notices.add("Peak at or above 0 dBTP.");
    if (active && r.hasSub && r.subCorr < 0)
      notices.add("Check sub in mono.");
    if (stereo && stats.paired && stats.corr < 0)
      notices.add("Negative stereo correlation.");
    if(owner.target.legacy.load()) notices.add("Legacy reference: reload file or learn again.");
    if (r.learning)
      notices.add("Learning from 10 s of active audio.");
    else if (!r.learned)
      notices.add("Load a WAV / AIFF file or learn from playback.");
    else if (active && index >= 0)
      notices.add(hz[index] + "-" + hz[index + 1] + " Hz: " + String(worst, 1) +
                  " dB vs reference. " + String(r.deviationSeconds[index], 1) +
                  " s outside tolerance.");
    else if (active)
      notices.add("Measured bands inside tolerance.");
    else
      notices.add("Waiting for audio.");
    g.setColour(Colour(0xff1a252e));
    g.fillRoundedRectangle(20, 567, 840, 62, 8);
    g.setColour(gold);
    g.setFont(FontOptions(16.f));
    g.drawFittedText(notices.joinIntoString("   "), 34, 571, 808, 54,
                     Justification::centredLeft, 3);
    label("MCP   /   " + owner.id.substring(0, 6), 24, 640, 400, 14, mint);
    g.setColour(white);
    g.setFont(FontOptions(15.f));
    g.drawFittedText(advice.isEmpty() ? "No mix note received." : advice, 24,
                     662, 832, 78, Justification::topLeft, 6);
  }
};
juce::AudioProcessorEditor *Monitor::createEditor() {
  return new BalancePanel(*this);
}

