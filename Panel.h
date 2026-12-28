using namespace juce;
class MonitorPanel final : public AudioProcessorEditor, private Timer {
  Monitor &owner;
  ComboBox bus, ref;
  TextButton clearMix{"Reset mix"};
  TextButton tabs[4];
  int page = 0, tick = 0;
  StringArray ids, names;
  String selected, note;
  bool seen = false;
  unsigned listRevision = 0;
  using Ptr = std::shared_ptr<const lab::View>;
  Ptr a, b;
  Reading levels;
  const Colour mint{0xff65eac6}, gold{0xffffbf63}, ink{0xffeef3f6},
      dim{0xffa4afb8}, line{0xff31383f};
  TextButton freeze{"Freeze"},hold{"Hold"},reset{"Clear"};
  ComboBox zoom,smoothing;
  ToggleButton sum{"Sum"};
  static constexpr int W=1080,D=680,M=540;
  using Curve=std::array<float,M>;
  Curve liveA{},liveB{},goalA{},goalB{},peakA{},peakB{};
  std::array<lab::Bin,lab::K> bins{};
  std::vector<std::pair<Ptr,Ptr>> pairs;
  lab::Scope scope;
  struct Row {std::array<float,lab::H> level{};bool attack=false;};
  std::deque<Row> heat;
  float mouseX=-1,mouseY=-1;
  double lo=20,hi=20000;
  int dominant=-1;
  bool init=false;
  void clearData(){
    peakA.fill(-120);peakB.fill(-120);heat.clear();pairs.clear();
    a.reset();b.reset();bins={};scope={};init=false;dominant=-1;
  }
  double freq(double u)const{return lo*std::pow(hi/lo,u);}
  float xAt(double hz)const{return float(72+970*std::log(hz/lo)/std::log(hi/lo));}
  void curve(const Ptr &v,Curve& out){
    if(!v){out.fill(-120);return;}
    auto val=[&](double hz){
      auto power=[&](const auto& data,int n){
        double k=hz*n/v->rate;
        int i=std::clamp(int(k),0,int(data.size())-2);
        return (1-(k-i))*data[i]+(k-i)*data[i+1];
      };
      if(hz<300 && v->ready && hz*v->length/v->rate<lab::K-1)
        return power(v->magnitude,v->length);
      return power(v->wide,Frame::N)*4./(double(Frame::N)*Frame::N);
    };
    for(int i=0;i<M;++i){
      double hz=freq(i/double(M-1)),p=0;
      int span=smoothing.getSelectedId()==1?0:smoothing.getSelectedId()==2?3:6;
      for(int j=-span;j<=span;++j)p+=val(std::clamp(hz*std::exp2(j/36.),20.,20000.));
      out[i]=float(db(std::sqrt(std::max(0.,p)/(2*span+1))));
    }
  }
  void analysePair(){
    bins={};dominant=-1;
    std::vector<float>x,y;
    long long previous=-1;
    for(auto it=pairs.rbegin();it!=pairs.rend();++it){
      auto &u=*it->first,&v=*it->second;
      if(previous>=0 && u.start!=previous+Frame::N){x.clear();y.clear();bins={};}
      previous=u.start;
      x.insert(x.end(),u.mono.begin(),u.mono.end());
      y.insert(y.end(),v.mono.begin(),v.mono.end());
      if(u.ready && v.ready)
        for(int k=1;k<lab::K && k*u.rate/u.length<=300;++k)
          if(k*u.rate/u.length>=20)bins[k].add(u.fine[k],v.fine[k]);
    }
    double strongest=0;
    for(int k=1;k<lab::K;++k){
      auto &z=bins[k];double p=std::min(z.aa,z.bb);
      if(z.reliable()&&p>strongest){dominant=k;strongest=p;}
    }
    if(page==1)scope.build(x,y,a->rate,a->role==1?1:(b->role==1?2:0));
  }
  void timerCallback() override {
    if(freeze.getToggleState()){
      clearMix.setEnabled(owner.requested.load()!=0);
      return;
    }
    ++tick;
    if(tick%3!=1){
      if(page==0 && init && a){
        for(int i=0;i<M;++i){
          liveA[i]+=.22f*(goalA[i]-liveA[i]);liveB[i]+=.22f*(goalB[i]-liveB[i]);
        }
        repaint();
      }
      return;
    }
    pairs.clear();
    bool wet=owner.requested.load()!=0;
    clearMix.setEnabled(wet);
    clearMix.setButtonText(wet?"Auto Mix active / Reset mix":"Auto Mix off");
    bus.setEnabled(!wet);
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
                if ((b || (fresh(x) && fresh(y))) && aligned(*x, *y) &&
                    std::abs(x->time - y->time) < 500) {
                  if(!b){a=x;b=y;}
                  pairs.emplace_back(x,y);
                  break;
                }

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
    if (tick % 60 == 1) {
      auto dir = File::getSpecialLocation(File::userHomeDirectory)
                     .getChildFile("Library/Application Support/CubaseBridge");
      auto file = dir.getChildFile(owner.id + ".txt");
      note = file.getSize() <= 4096 ? file.loadFileAsString().trim() : String();
      auto ms = Time::currentTimeMillis() - dir.getChildFile(owner.id + ".seen")
                                                .getLastModificationTime()
                                                .toMilliseconds();
      seen = ms >= 0 && ms < 10000;
    }
    if(a && (a!=oldA || b!=oldB)) {
      if(oldA && (oldA->rate!=a->rate || oldA->role!=a->role ||
          (oldB&&b&&b->role!=oldB->role) || a->start<oldA->start)) {
        heat.clear();peakA.fill(-120);peakB.fill(-120);init=false;
      }
      curve(a,goalA);curve(b,goalB);
      if(!init){liveA=goalA;liveB=goalB;init=true;}
      for(int i=0;i<M;++i){
        peakA[i]=std::max(peakA[i],goalA[i]);peakB[i]=std::max(peakB[i],goalB[i]);
      }
      if(b){
        analysePair();
        if(!oldB || oldB!=b){
          for(int t=0;t<lab::S;++t){
            Row row;
            auto& u=a->slices[t];auto& v=b->slices[t];
            row.attack=u.attack||v.attack;
            for(int j=0;j<lab::H;++j)row.level[j]=std::min(u.level[j],v.level[j]);
            heat.push_back(row);
          }
          while(heat.size()>size_t(6*a->rate/1024))heat.pop_front();
        }
      }
    }
    if (refreshList || a != oldA || b != oldB || seen != oldSeen || note != oldNote ||
        oldM != levels.m || oldPeak != levels.tp)
      repaint();
  }

  float sx()const{return float(getWidth())/W;}
  float sy()const{return float(getHeight())/D;}
  void setup(){
    int z=zoom.getSelectedId();
    lo=z==3?200:20;
    hi=page==1||z==2?300:z==3?5000:20000;
    zoom.setVisible(page==0||page==2);
    smoothing.setVisible(page==0);hold.setVisible(page==0);
    sum.setVisible(page==1);
    for(int i=0;i<4;i++)tabs[i].setToggleState(i==page,dontSendNotification);
    peakA.fill(-120);peakB.fill(-120);
    if(a){curve(a,goalA);curve(b,goalB);liveA=goalA;liveB=goalB;peakA=goalA;peakB=goalB;}
    if(page==1&&a&&b)analysePair();
    repaint();
  }
public:
#ifdef MONITOR_RENDER_TEST
  void exerciseViews(){
    stopTimer();
    auto make=[&](int role){
      lab::Analyzer dsp;
      std::vector<Ptr> history;
      Frame sample;
      sample.rate=44100;sample.channels=1;sample.role=role;
      Snapshot snap;
      for(int i=0;i<20;++i){
        sample.start=i*Frame::N;sample.seq=i;
        for(int j=0;j<Frame::N;++j){
          double t=(sample.start+j)/sample.rate;
          double env=std::exp(-std::fmod(t,.5)*13);
          sample.l[j]=float(.5*std::sin(lab::tau*45*t+(role==1?0:1))*
            (role==1?env:1-.85*env)+.1*std::sin(lab::tau*100*t));
        }
        snap.stats=analyse(sample);snap.start=sample.start;snap.role=role;snap.rate=sample.rate;
        auto frame=std::make_shared<lab::View>();
        dsp.push(sample,snap,*frame);
        history.push_back(frame);
      }
      return history;
    };
    auto x=make(1),y=make(2);
    a=x.back();b=y.back();selected="demo";
    bus.setSelectedItemIndex(a->role,dontSendNotification);
    ref.addItem("Bass / demo",2);
    ref.setSelectedId(2,dontSendNotification);
    for(int i=19;i>=0;--i)pairs.emplace_back(x[i],y[i]);
    for(int i=0;i<20;++i)for(int j=0;j<8;++j){
      Row r; r.attack=x[i]->slices[j].attack;
      for(int k=0;k<lab::H;++k)r.level[k]=std::min(x[i]->slices[j].level[k],y[i]->slices[j].level[k]);
      heat.push_back(r);
    }
    for(int width:{850,1080,1500}){
      setSize(width,width*D/W);
      for(page=0;page<4;++page){
        setup();
        for(int i=0;i<getNumChildComponents();++i){
          auto* c=getChildComponent(i);
          if(c->isVisible() && !getLocalBounds().contains(c->getBounds()))
            throw std::runtime_error("Clipped control");
        }
        auto img=createComponentSnapshot(getLocalBounds());
        if(!img.isValid()||img.getWidth()!=width)throw std::runtime_error("Invalid render");
        if(width==1080){
          auto file=File::getCurrentWorkingDirectory().getChildFile("Monitor-"+String(page)+".png");
          FileOutputStream out(file);
          if(!PNGImageFormat().writeImageToStream(img,out))throw std::runtime_error("PNG export");
        }
      }
    }
  }
#endif
  ~MonitorPanel() override {stopTimer();--viewers;}
  explicit MonitorPanel(Monitor &m):AudioProcessorEditor(m),owner(m){
    setOpaque(true);
    for(auto *c:{&bus,&ref,&zoom,&smoothing}){
      addAndMakeVisible(c);
      c->setColour(ComboBox::backgroundColourId,Colour(0xff192328));
      c->setColour(ComboBox::outlineColourId,line);
      c->setColour(ComboBox::textColourId,ink);
    }
    bus.addItemList(m.roles,1);ref.addItem("Off",1);ref.setSelectedId(1,dontSendNotification);
    bus.onChange=[this]{
      owner.role->beginChangeGesture();*owner.role=bus.getSelectedItemIndex();
      owner.role->endChangeGesture();clearData();freeze.setToggleState(false,dontSendNotification);
    };
    ref.onChange=[this]{
      int i=ref.getSelectedId()-2;
      selected=i>=0&&i<ids.size()?ids[i]:String();
      clearData();freeze.setToggleState(false,dontSendNotification);repaint();
    };
    zoom.addItemList(StringArray{"20 Hz - 20 kHz","20 - 300 Hz","200 Hz - 5 kHz"},1);
    smoothing.addItemList(StringArray{"Raw","1/6 octave","1/3 octave"},1);
    zoom.setSelectedId(1,dontSendNotification);smoothing.setSelectedId(2,dontSendNotification);
    zoom.onChange=smoothing.onChange=[this]{setup();};
    auto style=[&](TextButton &t){
      addAndMakeVisible(t);
      t.setColour(TextButton::buttonColourId,Colour(0xff1c282f));
      t.setColour(TextButton::buttonOnColourId,mint);
      t.setColour(TextButton::textColourOnId,Colour(0xff0a1718));
      t.setColour(TextButton::textColourOffId,ink);
    };
    StringArray titles{"Spectrum","Phase","Masking","MCP"};
    for(int i=0;i<4;i++){
      style(tabs[i]);tabs[i].setButtonText(titles[i]);
      tabs[i].onClick=[this,i]{page=i;setup();};
    }
    for(auto *t:{&freeze,&hold,&reset,&clearMix})style(*t);
    hold.setClickingTogglesState(true);freeze.setClickingTogglesState(true);
    hold.onClick=[this]{peakA=goalA;peakB=goalB;repaint();};
    freeze.onClick=[this]{repaint();};
    reset.onClick=[this]{clearData();freeze.setToggleState(false,dontSendNotification);repaint();};
    clearMix.onClick=[this]{owner.requested=0;freeze.setToggleState(false,dontSendNotification);
      owner.updateHostDisplay(AudioProcessor::ChangeDetails().withNonParameterStateChanged(true));};
    addAndMakeVisible(sum);sum.setToggleState(true,dontSendNotification);sum.onClick=[this]{repaint();};
    ++viewers;
    setResizable(true,true);setResizeLimits(850,550,2160,1360);setSize(W,D);
    setup();timerCallback();startTimerHz(60);
  }
  void resized() override{
    auto place=[&](Component &c,int x,int y,int w){c.setBounds(roundToInt(x*sx()),roundToInt(y*sy()),roundToInt(w*sx()),roundToInt(32*sy()));};
    place(bus,365,19,152);place(ref,622,19,221);place(freeze,863,19,98);place(reset,971,19,85);
    for(int i=0;i<4;++i)place(tabs[i],24+135*i,76,129);
    place(zoom,602,76,164);place(smoothing,778,76,162);place(hold,952,76,104);place(sum,947,76,105);
    place(clearMix,817,630,235);
  }
  void mouseMove(const MouseEvent& e) override {mouseX=e.position.x/sx();mouseY=e.position.y/sy();repaint();}
  void mouseExit(const MouseEvent&) override{mouseX=-1;repaint();}
  void paint(Graphics &g)override{
    g.fillAll(Colour(0xff0d1217));g.addTransform(AffineTransform::scale(sx(),sy()));
    auto text=[&](String s,int x,int y,int w,float size,Colour c){
      g.setColour(c);g.setFont(FontOptions(size));
      g.drawText(s,x,y,w,int(size+7),Justification::centredLeft);
    };
    auto rect=[&](int x,int y,int w,int h,Colour c){
      g.setColour(c);g.fillRoundedRectangle(float(x),float(y),float(w),float(h),7.f);
    };
    Colour bg(0xff131c23),violet(0xffb4a1ff),hot(0xffff796f);
    text("Cubase Monitor",24,14,230,26,ink);text("RC10",245,22,58,14,mint);
    text("BUS",315,23,48,13,mint);text("REFERENCE",529,23,95,13,gold);
    rect(24,128,1032,406,bg);
    text(a?owner.roles[a->role]:"Bus",44,137,156,15,mint);
    text(b?owner.roles[b->role]+"  /  "+selected.substring(0,6):"No aligned reference",205,137,240,15,b?gold:dim);
    text(freeze.getToggleState()?"FROZEN":a?"LIVE":"IDLE",966,137,84,13,freeze.getToggleState()?gold:dim);
    auto hzText=[](double f){return f>=1000?String(f/1000.,f<2000&&f!=1000?1:0)+"k":String(f,0);};
    bool hover=mouseX>=72&&mouseX<=1042&&mouseY>162&&mouseY<500;
    double hz=freq(std::clamp((mouseX-72.)/970.,0.,1.));
    auto grid=[&](int y0,int y1){
      for(int f:{20,30,40,60,80,100,150,200,300,400,600,800,1000,1500,2000,3000,5000,8000,10000,15000,20000}){
        if(f<lo||f>hi)continue;
        if(hi>5000&&(f==30||f==60||f==150||f==600||f==800||f==1500||f==8000||f==15000))continue;
        int x=int(xAt(f));g.setColour(line);g.drawVerticalLine(x,float(y0),float(y1));
        text(hzText(f),x-12,y1+4,44,12,dim);
      }
    };
    if(page==3){
      g.setColour(ink);g.setFont(FontOptions(19.f));
      g.drawFittedText(note.isEmpty()?"No report received for this instance.":note,55,180,960,300,Justification::topLeft,12);
    }else if(!a||(page!=0&&!b)){
      text(!a?"Start playback":selected.isEmpty()?"Choose a reference bus":"Waiting for matching sample positions",78,291,945,25,ink);
      text("Use one Monitor per independent bus in the same project.",78,335,895,17,dim);
    }else if(page==0){
      grid(176,495);
      auto y=[](double d){return float(176-319*std::clamp(d,-90.,0.)/90);};
      for(int d=0;d>=-90;d-=15){
        g.setColour(line);g.drawHorizontalLine(int(y(d)),72.f,1042.f);text(String(d),32,int(y(d))-9,38,12,dim);
      }
      auto draw=[&](const Curve& values,Colour c,bool isPeak){
        Path p;p.startNewSubPath(72,y(values[0]));
        for(int i=1;i<M;++i)p.lineTo(72+970.f*i/(M-1),y(values[i]));
        g.setColour(c.withAlpha(isPeak?.55f:1.f));g.strokePath(p,PathStrokeType(isPeak?1.f:2.f));
        if(!isPeak){
          p.lineTo(1042,495);p.lineTo(72,495);p.closeSubPath();
          g.setGradientFill(ColourGradient(c.withAlpha(.32f),0,176,c.withAlpha(.015f),0,495,false));g.fillPath(p);
        }
      };
      if(b)draw(liveB,gold,false);
      draw(liveA,mint,false);
      if(hold.getToggleState()){draw(peakA,mint,true);if(b)draw(peakB,gold,true);}
      if(hover){
        int i=std::clamp(roundToInt((mouseX-72)*(M-1)/970.f),0,M-1);
        int midi=roundToInt(69+12*std::log2(hz/440));
        String title=String(hz,1)+" Hz   "+MidiMessage::getMidiNoteName(midi,true,true,4)+"    "+String(liveA[i],1)+" dBFS";
        if(b)title+="    /    "+String(liveB[i],1)+" dBFS";
        text(title,451,135,505,16,ink);g.setColour(ink.withAlpha(.6f));g.drawVerticalLine(int(mouseX),176,495);
      }else text(a->ready?"Peak spectrum   /   dBFS":"Gathering low-frequency data",451,137,493,14,dim);
    }else if(page==1){
      int k=hover&&mouseY<326&&a->length?roundToInt(hz*a->length/a->rate):dominant;
      if(k>0&&k<lab::K&&bins[k].reliable()){
        auto &z=bins[k];
        text(String(k*a->rate/a->length,1)+" Hz    "+String(z.angle(),1)+" deg    Coh "+String(z.coherence(),2)+"    Sum "+String(z.loss(),1)+" dB",404,135,555,16,ink);
      }else text("Insufficient coherent energy",441,136,470,15,dim);
      grid(171,300);
      for(int i=-2;i<=2;++i){
        int y=235-32*i;g.setColour(i?line:dim);g.drawHorizontalLine(y,72,1042);text(String(i*90),29,y-9,43,12,dim);
      }
      if(a->ready)for(int i=1;i<lab::K;++i){
        auto &z=bins[i];if(!z.reliable())continue;
        float x=xAt(i*a->rate/a->length),y=float(235-z.angle()*64/180);
        float radius=float(std::clamp(5+std::log10(std::min(z.aa,z.bb)/z.count)*.55,1.5,5.));
        g.setColour((z.loss()<-3?hot:mint).withAlpha(float(z.coherence())));
        g.fillEllipse(x-radius,y-radius,radius*2,radius*2);
      }
      text("MID   /   BUS - REF",72,327,197,13,dim);
      text(scope.locked?"Kick trigger":"Free run",280,327,130,13,scope.locked?mint:dim);
      text(scope.delay.valid?"Bus lag "+String(scope.delay.samples)+" smp   "+String(scope.delay.samples*1000./a->rate,2)+" ms":"Lag unavailable",418,327,343,14,ink);
      text(std::isfinite(scope.loss)?"Sum vs power "+String(scope.loss,1)+" dB":"Sum unavailable",780,327,266,14,violet);
      if(scope.a.empty()) text("Collecting aligned waveforms",75,405,800,17,dim);
      else{
        double mx=.01;
        int n=int(scope.a.size());
        for(int i=0;i<n;++i)mx=std::max({mx,std::abs(double(scope.a[i])),std::abs(double(scope.b[i])),std::abs(double(scope.a[i]+scope.b[i]))});
        for(int j=0;j<=6;++j){
          int x=72+970*j/6;g.setColour(line);g.drawVerticalLine(x,360,496);
          text(String(30*j-(scope.locked?12:0))+" ms",x-18,500,67,12,dim);
        }
        g.setColour(line);g.drawHorizontalLine(427,72,1042);
        if(scope.locked){g.setColour(dim);g.drawVerticalLine(137,360,496);}
        for(int j=0;j<(sum.getToggleState()?3:2);++j){
          Path p;
          for(int i=0;i<n;++i){
            float v=j==0?scope.a[i]:j==1?scope.b[i]:scope.a[i]+scope.b[i];
            float x=72+970.f*i/(n-1),y=float(427-65*v/mx);
            if(!i)p.startNewSubPath(x,y);else p.lineTo(x,y);
          }
          g.setColour((j==0?mint:j==1?gold:violet).withAlpha(.85f));g.strokePath(p,PathStrokeType(1.35f));
        }
      }
    }else{
      int attacks=0,active=0;
      int pick=std::clamp(int(std::log(hz/20)/std::log(1000.)*lab::H),0,lab::H-1);
      float dy=float(291*1024/(6*a->rate));
      for(int i=0;i<int(heat.size());++i){
        auto &row=heat[heat.size()-1-i];float y=174+dy*i;
        if(row.attack){g.setColour(gold);g.fillRect(61.f,y,6.f,dy+1);++attacks;}
        if(row.level[pick]>-48)++active;
        for(int j=0;j<lab::H;++j){
          float x1=std::max(72.f,xAt(lab::hzAt(j/double(lab::H))));
          float x2=std::min(1042.f,xAt(lab::hzAt((j+1.)/lab::H)));
          if(x2<=x1||row.level[j]<-72)continue;
          float v=std::clamp((row.level[j]+72)/48.f,0.f,1.f);
          g.setColour(v<.55f?bg.interpolatedWith(mint,v/.55f):mint.interpolatedWith(hot,(v-.55f)/.45f));
          g.fillRect(x1,y,x2-x1+.4f,dy+.6f);
        }
      }
      grid(174,465);
      for(int i=0;i<6;++i)text(String(i)+"s",33,171+48*i,27,12,dim);
      text("Gold ticks = onsets      Shared energy:   -72 dBFS",73,497,395,14,dim);
      for(int i=0;i<130;++i){g.setColour(i<71?bg.interpolatedWith(mint,i/71.f):mint.interpolatedWith(hot,(i-71)/59.f));g.fillRect(470+i,503,1,10);}
      text("-24 dBFS    /    Overlap is not proof of masking",610,497,422,14,dim);
      if(hover&&!heat.empty() && mouseY>=174 && mouseY<174+heat.size()*dy){
        int i=std::clamp(int((mouseY-174)/dy),0,int(heat.size())-1);
        auto &row=heat[heat.size()-1-i];
        text(String(hz,0)+" Hz    "+String(row.level[pick],1)+" dBFS    "+String(int(100*active/heat.size()))+"% > -48 dBFS   "+(row.attack?"Attack":"Body"),387,135,573,15,ink);
      }else text("Shared energy  /  6 s   /   "+String(attacks)+" onset frames",432,136,482,14,dim);
    }
    StringArray namesM{"SAMPLE PEAK","RMS","L/R CORRELATION","TRUE PEAK","LOUDNESS M"};
    double vals[]{a?a->stats.peak:-120,a?a->stats.rms:-120,a?a->stats.corr:-120,levels.tp,levels.m};
    for(int i=0;i<5;++i){
      int x=24+i*208;rect(x,546,200,72,bg);
      text(namesM[i],x+13,552,179,12,dim);
      text(!a||vals[i]<=-120?String("--"):String(vals[i],i==2?2:1)+(i<2?" dBFS":i==3?" dBTP":i==4?" LUFS":""),x+13,574,180,23,i==3&&vals[i]>=0?hot:ink);
    }
    text(seen?"MCP connected":"MCP idle",26,636,154,14,seen?mint:dim);
    text(a?String(a->rate/1000,1)+" kHz    /    "+String(a->length)+" sample LF window    /    "+String(a->stats.stereo?"Stereo":"Mono or silent"):"No audio",190,636,608,14,dim);
  }
};
juce::AudioProcessorEditor *Monitor::createEditor(){return new MonitorPanel(*this);}
