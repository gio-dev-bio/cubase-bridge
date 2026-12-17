using namespace juce;
class MonitorPanel final : public AudioProcessorEditor, private Timer {
  Monitor &owner;
  ComboBox bus, ref;
  TextButton tabs[4], resetMix{"Reset mix"};
  Label mixLabel;
  int page = 0, tick = 0;
  StringArray ids, names;
  String selected, note;
  bool seen = false;
  unsigned listRevision = 0;
  using Ptr = std::shared_ptr<const DisplayFrame>;
  Ptr a, b;
  Reading levels;
  const Colour mint{0xff65eac6}, gold{0xffffbf63}, ink{0xffeef3f6},
      dim{0xffa4afb8}, line{0xff31383f};
  void timerCallback() override {
    auto word=owner.mix.target.load();
    resetMix.setEnabled(word!=0);
    mixLabel.setText(word ? "Auto Mix    "+String((int(word&127)-60)/10.,1)+" dB     EQ  -"+String(((word>>7)&31)/10.,1)+" dB @ "+String(int((word>>12)&16383))+" Hz     Comp  "+(((word>>26)&31)?String(-int((word>>26)&31))+" dB":"Off")+"   "+(((word>>31)&3)==1?"Mid":(((word>>31)&3)==2?"Side":"Stereo"))+"  S<120 -"+String(((word>>33)&63)/10.,1)+" dB" : String("Auto Mix    /    Dry"),dontSendNotification);
    bus.setSelectedItemIndex(owner.role->getIndex(), dontSendNotification);
    StringArray next, labels;
    bool refreshList = false;
    auto oldA = std::move(a), oldB = std::move(b);
    const bool oldSeen = seen;
    const auto oldNote = note;
    const double oldM = levels.m, oldPeak = levels.tp;

    double now = Time::getMillisecondCounterHiRes();
    auto fresh = [now](const Ptr &f) { return now - f->time < 1250; };
    {
      std::lock_guard<std::mutex> lock(guard);
      levels = owner.reading;
      if (streamRevision != listRevision) {
        listRevision = streamRevision;
        refreshList = true;
        for (auto &e : streams)
          if (e.first != owner.id) {
            next.add(e.first);
            labels.add(e.second.name);
          }
      }
      auto self = streams.find(owner.id), other = streams.find(selected);
      if (self != streams.end() && !self->second.frames.empty()) {
        auto &history = self->second.frames;
        if (fresh(history.front()) &&
            history.front()->role == owner.role->getIndex()) {
          a = history.front();
          if (other != streams.end()) {
            for (auto &x : history) {
              for (auto &y : other->second.frames)
                if (fresh(x) && fresh(y) && aligned(*x, *y) &&
                    std::abs(x->time - y->time) < 500) {
                  a = x;
                  b = y;
                  break;
                }
              if (b)
                break;
            }
          }
        }
      }
    }
    if (refreshList && (next != ids || labels != names)) {
      ids = next;
      names = labels;
      if (!ids.contains(selected))
        selected.clear();
      ref.clear(dontSendNotification);
      ref.addItem("Off", 1);
      ref.addItemList(names, 2);
      ref.setSelectedId(ids.indexOf(selected) + 2, dontSendNotification);
    }
    if (++tick % 8 == 1) {
      auto dir = File::getSpecialLocation(File::userHomeDirectory)
                     .getChildFile("Library/Application Support/CubaseBridge");
      auto file = dir.getChildFile(owner.id + ".txt");
      note = file.getSize() <= 4096 ? file.loadFileAsString().trim() : String();
      auto ms = Time::currentTimeMillis() - dir.getChildFile(owner.id + ".seen")
                                                .getLastModificationTime()
                                                .toMilliseconds();
      seen = ms >= 0 && ms < 10000;
    }
    if (refreshList || a != oldA || b != oldB || seen != oldSeen || note != oldNote ||
        oldM != levels.m || oldPeak != levels.tp)
      repaint();
  }

public:
  explicit MonitorPanel(Monitor &m) : AudioProcessorEditor(m), owner(m) {
    setOpaque(true);
    setSize(820, 612);
    addAndMakeVisible(resetMix);
    addAndMakeVisible(mixLabel);
    mixLabel.setColour(Label::textColourId,mint);
    mixLabel.setBounds(22,571,635,32);
    resetMix.setBounds(665,571,130,30);
    resetMix.onClick=[this]{owner.mix.target.store(0);owner.updateHostDisplay();};
    bus.addItemList(m.roles, 1);
    ref.addItem("Off", 1);
    ref.setSelectedId(1, dontSendNotification);
    for (auto *c : {&bus, &ref}) {
      addAndMakeVisible(c);
      c->setColour(ComboBox::backgroundColourId, Colour(0xff20272d));
      c->setColour(ComboBox::outlineColourId, line);
    }
    bus.setBounds(344, 14, 146, 32);
    ref.setBounds(602, 14, 196, 32);
    bus.onChange = [this] {
      owner.role->beginChangeGesture();
      *owner.role = bus.getSelectedItemIndex();
      owner.role->endChangeGesture();
    };
    ref.onChange = [this] {
      int n = ref.getSelectedId() - 2;
      selected = n >= 0 ? ids[n] : String();
      timerCallback();
      repaint();
    };
    StringArray titles{"Spectrum", "Phase", "Masking", "AI Analysis"};
    for (int i = 0; i < 4; i++) {
      auto &t = tabs[i];
      addAndMakeVisible(t);
      t.setButtonText(titles[i]);
      t.setBounds(22 + i * 195, 65, 191, 32);
      t.setColour(TextButton::buttonColourId, Colour(0xff20272d));
      t.setColour(TextButton::buttonOnColourId, mint);
      t.setColour(TextButton::textColourOnId, Colour(0xff101416));
      t.onClick = [this, i] {
        page = i;
        for (int j = 0; j < 4; j++)
          tabs[j].setToggleState(i == j, dontSendNotification);
        repaint();
      };
    }
    tabs[0].setToggleState(true, dontSendNotification);
    timerCallback();
    startTimerHz(12);
  }
  void paint(Graphics &g) override {
    g.fillAll(Colour(0xff101417));
    auto label = [&](String s, int x, int y, int w, float size, Colour colour) {
      g.setColour(colour);
      g.setFont(FontOptions(size));
      g.drawText(s, x, y, w, int(size + 6), Justification::centredLeft);
    };
    label("Cubase Monitor", 22, 13, 236, 25, ink);
    label("Bus", 304, 19, 40, 15, mint);
    label("Reference", 516, 19, 85, 15, gold);
    g.setColour(Colour(0xff181e23));
    g.fillRoundedRectangle(22, 111, 776, 222, 8);
    if (page == 3) {
      label("MCP   /   " + owner.roles[owner.role->getIndex()] + "   " +
                owner.id.substring(0, 6),
            40, 126, 720, 17, mint);
      g.setColour(ink);
      g.setFont(FontOptions(18.f));
      g.drawFittedText(note.isEmpty()
                           ? "No analysis received. Ask your MCP client to "
                             "call meters, then send_advice for this instance."
                           : note,
                       40, 162, 730, 153, Justification::topLeft, 7, 0.8f);
    } else if (!a || (page != 0 && !b)) {
      label(!a                   ? "Waiting for audio"
            : selected.isEmpty() ? "Select a reference"
                                 : "Waiting for matching project samples",
            44, 184, 700, 23, ink);
      label("Start playback in Cubase to compare two active instances.", 44,
            224, 700, 16, dim);
    } else {
      const int last =
          std::min(int(a->power.size()) - 1, int(300 * Frame::N / a->rate));
      const int first = std::max(1, int(std::ceil(20 * Frame::N / a->rate)));
      auto x = [](double hz) {
        return float(75 + 695 * std::log(hz / 20) / std::log(15.));
      };
      auto y = [](double d) {
        return float(154 - 140 * std::clamp(d, -72., 0.) / 72);
      };
      String title = page == 0   ? "Spectrum   /   20 - 300 Hz"
                     : page == 1 ? "Phase   /   Bus minus reference (mono)"
                                 : "Masking   /   Shared level (lower of both)";
      label(title, 40, 119, 445, 16, ink);
      label(b                    ? "Aligned"
            : selected.isEmpty() ? "Bus only"
                                 : "Reference not aligned",
            580, 119, 210, 14, b ? mint : dim);
      for (int hz : {20, 30, 40, 60, 80, 100, 150, 200, 300}) {
        g.setColour(line);
        g.drawVerticalLine(int(x(hz)), 154, 294);
        label(String(hz), int(x(hz)) - 10, 298, 48, 13, dim);
      }
      for (int i = 0; i <= 4; i++) {
        g.setColour(line);
        g.drawHorizontalLine(154 + 35 * i, 75, 770);
        label(String(page == 1 ? 180 - 90 * i : -18 * i), 33, 145 + 35 * i, 41,
              13, dim);
      }
      auto trace = [&](const DisplayFrame &v, Colour col) {
        Path p;
        bool drawing = false;
        double previous = 0;
        for (int k = first; k <= last; k++) {
          float xx = x(k * a->rate / Frame::N);
          double d = page == 1   ? phaseAt(*a, *b, k)
                     : page == 2 ? overlap(*a, *b, k)
                                 : v.level(k);
          if (!std::isfinite(d)) {
            drawing = false;
            continue;
          }
          float yy = page == 1 ? float(224 - 70 * d / 180) : y(d);
          if (page == 1) {
            g.setColour(col);
            g.fillEllipse(xx - 2, yy - 2, 4, 4);
            if (std::abs(previous - d) > 180)
              drawing = false;
          }
          if (drawing)
            p.lineTo(xx, yy);
          else
            p.startNewSubPath(xx, yy);
          previous = d;
          drawing = true;
        }
        g.setColour(col);
        g.strokePath(p, PathStrokeType(2.f));
      };
      trace(*a, page == 2 ? gold : mint);
      if (page == 0 && b)
        trace(*b, gold);
      label(page == 1 ? "deg" : "dBFS", 32, 299, 42, 12, dim);
    }
    StringArray meters{"Sample Peak", "RMS", "L/R Correlation"};
    for (int i = 0; i < 3; i++) {
      int xx = 24 + i * 262;
      label(meters[i], xx, 348, 240, 15, dim);
      double v = a ? (i == 0   ? a->stats.peak
                      : i == 1 ? a->stats.rms
                               : a->stats.corr)
                   : 0;
      label(a ? String(v, i == 2 ? 2 : 1) + (i == 2 ? "" : " dBFS") : "--", xx,
            371, 244, 26, ink);
    }
    StringArray bands{"20-60 Hz", "60-120 Hz", "120-300 Hz", "300 Hz-4 kHz",
                      "4-20 kHz"};
    for (int i = 0; i < 5; i++) {
      int xx = 24 + i * 157;
      label(bands[i], xx, 429, 150, 15, dim);
      g.setColour(line);
      g.fillRect(xx, 460, 140, 6);
      if (a) {
        g.setColour(mint);
        g.fillRect(xx, 460,
                   int(140 * std::clamp(1 + a->bands[i] / 72., 0., 1.)), 6);
      }
      label(a ? String(a->bands[i], 1) + " dBFS" : "--", xx, 474, 150, 16, ink);
    }
    g.setColour(line);
    g.drawHorizontalLine(520, 22, 798);
    label(seen ? "Bridge received data recently"
               : "Bridge reception unconfirmed",
          24, 534, 400, 15, seen ? mint : dim);
    if (a)
      label("M " + (levels.m <= -120 ? String("--") : String(levels.m, 1)) +
                " LUFS   /   " + String(levels.tp, 1) + " dBTP",
            326, 534, 260, 14, mint);
    label(a ? String(a->rate / 1000., 1) + " kHz   /   8192 samples" : "Idle",
          595, 534, 200, 15, dim);
  }
};
juce::AudioProcessorEditor *Monitor::createEditor() {
  return new MonitorPanel(*this);
}
