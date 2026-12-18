#include <juce_audio_processors/juce_audio_processors.h>
#include <array>
#include <atomic>
#include <cmath>
#include <memory>
#include <type_traits>
#include "Role.h"
using namespace juce;

namespace cb {
using Plugin=AudioPluginInstance;
constexpr int count=3;
const String defaults[count]={"FabFilter Pro-Q 4","FabFilter Pro-C 2","FabFilter Pro-Q 4"};
const String tasks[count]={"Correzione","Dinamica","Mid / Side"};
static File rootDir(){return File::getSpecialLocation(File::userHomeDirectory).getChildFile("Library/Application Support/CubaseBridge/Racks");}
static String uid(){return Uuid().toString();}
static var object(){return var(new DynamicObject());}
static void put(var& v,const Identifier& k,const var& x){v.getDynamicObject()->setProperty(k,x);}
static bool allowed(File f){
    if(!f.hasFileExtension("vst3") || f.getFileNameWithoutExtension().equalsIgnoreCase("Cubase Rack"))return false;
   #if JUCE_MAC && !defined(RACK_CHECK)
    return f.isAChildOf(File("/Library/Audio/Plug-Ins/VST3")) || f.isAChildOf(File::getSpecialLocation(File::userHomeDirectory).getChildFile("Library/Audio/Plug-Ins/VST3"));
   #else
    return true;
   #endif
}
struct Delay {
    AudioBuffer<double> mem;
    int pos=0, mask=0;
    void prepare(int latency){
        const int size=nextPowerOfTwo(jmax(32768,latency+1));
        mem.setSize(2,size); mask=size-1;
        reset();
    }
    void reset(){mem.clear();pos=0;}
    template<typename T>
    void render(AudioBuffer<T>& b,AudioBuffer<double>& dry,int ch,int n,int d) noexcept {
        for(int c=0;c<ch;++c){
            const auto* src=b.getReadPointer(c);
            auto* dst=dry.getWritePointer(c);
            auto* line=mem.getWritePointer(c);
            if(!d){for(int i=0;i<n;++i)dst[i]=src[i];}
            for(int i=0;i<n;++i){
                const int at=pos+i;
                if(d)dst[i]=line[(at-d)&mask];
                line[at&mask]=src[i];
            }
        }
        pos=(pos+n)&mask;
    }
};
struct Slot {
    std::unique_ptr<Plugin> fx;
    PluginDescription desc;
    MemoryBlock missing,undo;
    String token=uid(),problem,classKey;
    bool undoOff=true;
    std::atomic<bool> bypass{true};
    bool ready=false,wide=false,hasUndo=false;
    int inputs=0,latency=0;
    double wet=0,tail=0;
    Delay delay;
    void release(){
        if(fx && ready)fx->releaseResources();
        ready=false;
    }
    ~Slot(){release();}
    void setup(double rate,int block,int main,int aux,bool use64,bool offline){
        release();
        latency=0; tail=0;
        if(!fx)return;
        auto layout=fx->getBusesLayout();
        if(layout.inputBuses.isEmpty()||layout.outputBuses.isEmpty()){problem="Ingressi non compatibili";return;}
        auto primary=AudioChannelSet::canonicalChannelSet(main);
        layout.inputBuses.getReference(0)=primary;layout.outputBuses.getReference(0)=primary;
        for(int i=1;i<layout.outputBuses.size();++i)layout.outputBuses.getReference(i)=AudioChannelSet::disabled();
        for(int i=1;i<layout.inputBuses.size();++i)layout.inputBuses.getReference(i)=AudioChannelSet::disabled();
        if(aux && layout.inputBuses.size()>1)layout.inputBuses.getReference(1)=AudioChannelSet::canonicalChannelSet(aux);
        if(!fx->setBusesLayout(layout)){
            if(layout.inputBuses.size()<2){problem="Formato non disponibile";return;}
            layout.inputBuses.getReference(1)=AudioChannelSet::disabled();
            if(!fx->setBusesLayout(layout)){problem="Formato non disponibile";return;}
        }
        inputs=fx->getTotalNumInputChannels();
        if(inputs<main || inputs>main+aux || fx->getTotalNumOutputChannels()!=main){problem="Canali incompatibili";return;}
        wide=use64 && fx->supportsDoublePrecisionProcessing();
        fx->setProcessingPrecision(wide?AudioProcessor::doublePrecision:AudioProcessor::singlePrecision);
        fx->setNonRealtime(offline);
        fx->setRateAndBufferSizeDetails(rate,block);
        fx->prepareToPlay(rate,block);
        ready=true;
        latency=fx->getLatencySamples();
        if(latency<0 || latency>2097152){release();latency=0;problem="Latenza fuori limite";return;}
        delay.prepare(latency);
        wet=bypass.load()?0.:1.;
        tail=fx->getTailLengthSeconds();
        problem.clear();
    }
};

class Rack final: public AudioProcessor,private Timer,private AsyncUpdater,private AudioProcessorListener {
public:
    VST3PluginFormat fmt;
    std::array<std::unique_ptr<Slot>,count> slots;
    String id=uid(),label,notice,hostName;
    RoleDetector detector;
    void updateTrackProperties(const TrackProperties& p) override {
        const ScopedLock l(management);
        hostName=p.name.value_or(String{}).trim().substring(0,128);
    }
    bool armed=false,prepared=false;
    double rate=44100,step=1./441;
    int chunk=512,mainCh=2,sideCh=0;
    std::atomic<double> tail{0};
    std::atomic<bool> dirty{false},latencyDirty{false};
    AudioBuffer<double> dry,aux64;
    AudioBuffer<float> aux32;
    AudioBuffer<float> tmp;
    MidiBuffer empty;
    CriticalSection management;
    MemoryBlock pending;
    int revision=0;
    std::function<void()> dismiss;
    File directory=rootDir();
    Rack():AudioProcessor(BusesProperties().withInput("Input",AudioChannelSet::stereo(),true)
       .withInput("Sidechain",AudioChannelSet::stereo(),false).withOutput("Output",AudioChannelSet::stereo(),true)){
        for(auto& s:slots)s=std::make_unique<Slot>();
        directory.createDirectory();
        startTimer(175);
    }
    ~Rack() override {
        stopTimer();cancelPendingUpdate();
        for(auto& s:slots)if(s->fx)s->fx->removeListener(this);
        for(auto ext:{".live",".cmd",".reply"})directory.getChildFile(id+ext).deleteFile();
    }
    const String getName()const override{return "Cubase Rack";}
    bool isBusesLayoutSupported(const BusesLayout& l)const override{
        auto a=l.getMainInputChannelSet(),b=l.getChannelSet(true,1);
        return (a==AudioChannelSet::mono()||a==AudioChannelSet::stereo())&&a==l.getMainOutputChannelSet()&&
          (b.isDisabled()||b==AudioChannelSet::mono()||b==AudioChannelSet::stereo());
    }
    bool supportsDoublePrecisionProcessing()const override{return true;}
    double getTailLengthSeconds()const override{return tail.load();}
    bool acceptsMidi()const override{return false;}
    bool producesMidi()const override{return false;}
    int getNumPrograms()override{return 1;}
    int getCurrentProgram()override{return 0;}
    void setCurrentProgram(int)override{}
    const String getProgramName(int)override{return {};}
    void changeProgramName(int,const String&)override{}
    void audioProcessorParameterChanged(AudioProcessor*,int,float) override {dirty.store(true);}
    void audioProcessorChanged(AudioProcessor*,const AudioProcessor::ChangeDetails& d)override{
        if(d.latencyChanged)latencyDirty.store(true);
        if(d.nonParameterStateChanged||d.programChanged)dirty.store(true);
    }
    void report(){
        double t=0;int samples=0;
        for(auto& s:slots)if(s->ready){samples+=s->latency;t+=s->tail;}
        tail.store(t);if(getLatencySamples()!=samples)setLatencySamples(samples);
    }
    void init(Slot& s){s.setup(rate,chunk,mainCh,sideCh,isUsingDoublePrecision(),isNonRealtime());}
    void prepareToPlay(double sr,int n)override{
        const ScopedLock l(management);
        detector.prepare(sr);
        rate=sr;chunk=jmax(32,n);mainCh=getMainBusNumInputChannels();sideCh=getTotalNumInputChannels()-mainCh;
        step=1./jmax(1.,sr*.012);
        dry.setSize(2,chunk);aux32.setSize(2,chunk);aux64.setSize(2,chunk);tmp.setSize(4,chunk);empty.ensureSize(4096);
        for(auto& s:slots)init(*s);
        prepared=true;report();
    }
    void releaseResources()override{
        const ScopedLock l(management);
        prepared=false;for(auto& s:slots)s->release();
    }
    void reset()override{
        for(auto& s:slots)if(s->ready){s->delay.reset();s->fx->reset();s->wet=s->bypass.load()?0:1;}
    }
    template<typename T>
    void render(AudioBuffer<T>& b,bool allDry)noexcept{
        ScopedNoDenormals noDenormals;
        if(!prepared||b.getNumChannels()<mainCh+sideCh)return;
        if(mainCh>0) detector.feed(b.getReadPointer(0),b.getNumSamples());
        for(int offset=0;offset<b.getNumSamples();offset+=chunk){
            const int n=jmin(chunk,b.getNumSamples()-offset);
            T* ptr[4]{};
            for(int c=0;c<mainCh+sideCh;c++)ptr[c]=b.getWritePointer(c,offset);
            AudioBuffer<T> view(ptr,mainCh,n);
            for(auto& holder:slots){
                auto& s=*holder;
                if(!s.ready)continue;
                const bool off=allDry||s.bypass.load(std::memory_order_relaxed);
                if(!s.latency && off && s.wet==0)continue;
                const bool blend=off||s.wet<1.;
                if(s.latency||blend)s.delay.render(view,dry,mainCh,n,s.latency);
                for(int c=mainCh;c<s.inputs;c++){
                    if constexpr(std::is_same_v<T,double>)ptr[c]=aux64.getWritePointer(c-mainCh);
                    else ptr[c]=aux32.getWritePointer(c-mainCh);
                    std::copy_n(b.getReadPointer(c,offset),n,ptr[c]);
                }
                empty.clear();
                s.fx->setPlayHead(getPlayHead());
                if constexpr(std::is_same_v<T,double>){
                    if(!s.wide){
                        for(int c=0;c<s.inputs;c++)for(int i=0;i<n;i++)tmp.setSample(c,i,float(ptr[c][i]));
                        AudioBuffer<float> in(tmp.getArrayOfWritePointers(),s.inputs,n);
                        s.fx->processBlock(in,empty);
                        for(int c=0;c<mainCh;c++)for(int i=0;i<n;i++)ptr[c][i]=in.getSample(c,i);
                    }else{
                        AudioBuffer<T> in(ptr,s.inputs,n);s.fx->processBlock(in,empty);
                    }
                }else{
                    AudioBuffer<T> in(ptr,s.inputs,n);s.fx->processBlock(in,empty);
                }
                if(blend)for(int i=0;i<n;i++){
                    s.wet=jlimit(0.,1.,s.wet+(off?-step:step));
                    for(int c=0;c<mainCh;c++){
                        const double x=dry.getSample(c,i);
                        ptr[c][i]=s.wet==0?T(x):T(x+s.wet*(double(ptr[c][i])-x));
                    }
                }
            }
        }
    }
    void processBlock(AudioBuffer<float>& b,MidiBuffer&)override{render(b,false);}
    void processBlock(AudioBuffer<double>& b,MidiBuffer&)override{render(b,false);}
    void processBlockBypassed(AudioBuffer<float>& b,MidiBuffer&)override{render(b,true);}
    void processBlockBypassed(AudioBuffer<double>& b,MidiBuffer&)override{render(b,true);}
    bool hasEditor()const override{return true;}
    AudioProcessorEditor* createEditor()override;

    std::unique_ptr<Slot> load(const File& file,const String& cls={},const MemoryBlock& data={}){
        auto s=std::make_unique<Slot>();
        s->desc.fileOrIdentifier=file.getFullPathName();
        s->desc.name=file.getFileNameWithoutExtension();
        s->missing=data;s->classKey=cls;
        if(!allowed(file)||!file.exists()){s->problem="VST3 assente o non ammesso";return s;}
        OwnedArray<PluginDescription> types;
        fmt.findAllTypesForFile(types,file.getFullPathName());
        for(auto* d:types){
            if(d->isInstrument||d->name=="Cubase Rack")continue;
            if(cls.isNotEmpty()&&d->createIdentifierString()!=cls)continue;
            s->desc=*d;s->classKey=d->createIdentifierString();
            s->fx=fmt.createInstanceFromDescription(*d,rate,chunk,s->problem);
            if(!s->fx)continue;
            if(s->fx->getMainBusNumInputChannels()<1||s->fx->getMainBusNumOutputChannels()<1){s->fx.reset();continue;}
            if(data.getSize())s->fx->setStateInformation(data.getData(),int(data.getSize()));
            s->missing.reset();
            s->fx->addListener(this);
            return s;
        }
        if(s->problem.isEmpty())s->problem="Effetto non disponibile";
        return s;
    }
    void replace(int i,std::unique_ptr<Slot> s){
        const ScopedLock l(management);
        if(dismiss)dismiss();
        if(prepared)init(*s);
        {
            const ScopedLock lock(getCallbackLock());
            std::swap(slots[i],s);
        }
        if(s->fx)s->fx->removeListener(this);
        revision++;report();dirty=true;
    }
    void move(int i,int j){
        const ScopedLock l(management);
        if(dismiss)dismiss();
        const ScopedLock lock(getCallbackLock());
        std::swap(slots[i],slots[j]);revision++;dirty=true;
    }
    void preset(){
        File roots[]={File("/Library/Audio/Plug-Ins/VST3"),File::getSpecialLocation(File::userHomeDirectory).getChildFile("Library/Audio/Plug-Ins/VST3")};
        for(int i=0;i<count;i++){
            File f=roots[0].getChildFile(defaults[i]+".vst3");
            for(auto& dir:roots){
                auto matches=dir.findChildFiles(File::findDirectories|File::findFiles,true,defaults[i]+".vst3");
                if(!matches.isEmpty()){f=matches[0];break;}
            }
            replace(i,load(f));
        }
        notice="Catena caricata in bypass. Apri gli effetti e attivali singolarmente.";
    }
    void getStateInformation(MemoryBlock& dest)override{
        const ScopedLock l(management);
        if(pending.getSize()){dest=pending;return;}
        XmlElement x("CubaseRack");x.setAttribute("version",1);x.setAttribute("label",label);
        for(auto& s:slots){
            auto* e=x.createNewChildElement("slot");e->setAttribute("off",s->bypass.load());
            if(s->desc.fileOrIdentifier.isEmpty())continue;
            e->setAttribute("path",s->desc.fileOrIdentifier);
            e->setAttribute("class",s->classKey);
            MemoryBlock data=s->missing;
            if(s->fx)s->fx->getStateInformation(data);
            e->setAttribute("state",data.toBase64Encoding());
        }
        copyXmlToBinary(x,dest);
    }
    void setStateInformation(const void* data,int n)override{
        if(n<=0||n>128*1024*1024)return;
        {const ScopedLock l(management);pending=MemoryBlock(data,size_t(n));}
        if(MessageManager::getInstance()->isThisTheMessageThread())handleAsyncUpdate();else triggerAsyncUpdate();
    }
    void handleAsyncUpdate()override{
        const ScopedLock l(management);
        if(!pending.getSize())return;
        auto x=getXmlFromBinary(pending.getData(),int(pending.getSize()));
        pending.reset();
        if(!x||!x->hasTagName("CubaseRack")||x->getIntAttribute("version")!=1||x->getNumChildElements()!=count)return;
        armed=false;label=x->getStringAttribute("label").substring(0,64);
        for(int i=0;i<count;i++){
            auto* e=x->getChildElement(i);auto path=e->getStringAttribute("path");
            MemoryBlock data;data.fromBase64Encoding(e->getStringAttribute("state"));
            auto s=File::isAbsolutePath(path)?load(File(path),e->getStringAttribute("class"),data):std::make_unique<Slot>();
            s->bypass=e->getBoolAttribute("off",true);replace(i,std::move(s));
        }
    }
    int ticks=0;
    var status(){
        auto r=object();put(r,"rack",id);put(r,"label",label.trim());put(r,"track_name",hostName);
        put(r,"audio_role",String(detector.name()));put(r,"armed",armed);
        put(r,"latency",getLatencySamples());put(r,"rate",rate);put(r,"aux",sideCh);
        Array<var> list;
        int i=0;
        for(auto& h:slots){
            auto& s=*h;auto a=object();
            put(a,"slot",++i);put(a,"token",s.token);put(a,"name",s.desc.name);
            put(a,"bypass",s.bypass.load());put(a,"ready",s.ready);
            put(a,"error",s.problem);put(a,"latency",s.latency);put(a,"undo",s.hasUndo);
            put(a,"precision",s.wide?64:32);put(a,"sidechain",s.ready&&s.inputs>mainCh);
            list.add(a);
        }
        put(r,"slots",list);return r;
    }
    void timerCallback()override;
    var request(const var&);
};
}

namespace cb {
static var error(const String& reason){auto r=object();put(r,"error",reason);return r;}
static bool numeric(const var& v){return v.isInt()||v.isInt64()||v.isDouble();}
static var parameter(HostedAudioProcessorParameter& p){
    auto r=object();
    const float value=p.getValue();
    put(r,"id",p.getParameterID());put(r,"name",p.getName(100));put(r,"unit",p.getLabel());
    put(r,"value",double(value));put(r,"text",p.getText(value,96));
    put(r,"automatable",p.isAutomatable());put(r,"steps",p.isDiscrete()?p.getNumSteps():0);
    return r;
}
var Rack::request(const var& cmd){
    const String action=cmd["action"].toString();
    if(action=="status")return status();
    const int n=int(cmd["slot"])-1;
    if(n<0||n>=count)return error("Unknown slot");
    auto& s=*slots[n];
    if(!s.fx||cmd["token"].toString()!=s.token)return error("Missing or replaced plug-in");
    auto& fx=*s.fx;
    if(action=="list"){
        auto r=object();
        const int offset=jmax(0,int(cmd["offset"]));
        const auto search=cmd["search"].toString();
        Array<var> list; int matches=0;
        for(int i=0;i<fx.getParameters().size();i++){
            auto* p=fx.getHostedParameter(i);
            if(!p|| (search.isNotEmpty()&&!p->getName(96).containsIgnoreCase(search)&&p->getParameterID()!=search))continue;
            if(matches++>=offset&&list.size()<32)list.add(parameter(*p));
        }
        put(r,"matches",matches);put(r,"parameters",list);return r;
    }
    if(!armed||!s.ready)return error("Enable AI in this Rack and activate audio");
    if(action=="undo"){
        if(!s.hasUndo)return error("No undo for this slot");
        fx.setStateInformation(s.undo.getData(),int(s.undo.getSize()));
        s.bypass=s.undoOff;s.hasUndo=false;s.undo.reset();dirty=true;return status();
    }
    if(action!="edit"&&action!="bypass")return error("Unknown command");
    struct Edit {HostedAudioProcessorParameter* p;float v;};
    std::vector<Edit> edits;
    if(action=="edit"){
        auto* arr=cmd["changes"].getArray();
        if(!arr||arr->isEmpty()||arr->size()>16)return error("Use 1 to 16 parameters");
        for(const auto& item:*arr){
            HostedAudioProcessorParameter* p=nullptr;
            for(int i=0;i<fx.getParameters().size();++i){
                auto* q=fx.getHostedParameter(i);
                if(q && q->getParameterID()==item["id"].toString()){p=q;break;}
            }
            if(!p||!p->isAutomatable()||p==fx.getBypassParameter())return error("Parameter unavailable");
            if(!numeric(item["value"])||!numeric(item["expected"]))return error("Expected value required");
            double val=double(item["value"]),was=double(item["expected"]);
            if(!(val>=0&&val<=1&&std::abs(was-p->getValue())<=.00001))return error("Stale value or invalid range");
            for(auto& e:edits)if(e.p==p)return error("Duplicate parameter");
            edits.push_back({p,float(val)});
        }
    }else if(!cmd["off"].isBool())return error("Bypass needs a boolean");
    auto r=object();
    if(bool(cmd["apply"])){
        MemoryBlock data;fx.getStateInformation(data);
        if(data.getSize()==0 || data.getSize()>64*1024*1024)return error("Cannot snapshot this plugin");
        s.undo.swapWith(data);s.undoOff=s.bypass.load();s.hasUndo=true;
        if(action=="bypass")s.bypass=bool(cmd["off"]);
        for(auto& e:edits){
            e.p->beginChangeGesture();e.p->setValueNotifyingHost(e.v);e.p->endChangeGesture();
        }
        dirty=true;
    }
    Array<var> changed;
    for(auto& e:edits){
        auto a=parameter(*e.p);put(a,"requested_text",e.p->getText(e.v,96));changed.add(a);
    }
    put(r,"parameters",changed);put(r,"submitted",bool(cmd["apply"]));put(r,"bypass",s.bypass.load());
    return r;
}
static void writeJson(const File& file,const var& value){
    auto data=JSON::toString(value,true,12);
    file.replaceWithData(data.toRawUTF8(),data.getNumBytesAsUTF8());
}
void Rack::timerCallback(){
    const ScopedTryLock l(management);if(!l.isLocked())return;
    if(latencyDirty.exchange(false)){
        for(auto& h:slots)if(h->ready){
            auto& s=*h;auto n=s.fx->getLatencySamples();
            if(n!=s.latency&&n>=0&&n<=2097152){
                Delay fresh;
                if(n>s.delay.mask)fresh.prepare(n);
                const ScopedLock lock(getCallbackLock());
                if(n>s.delay.mask)std::swap(s.delay,fresh);
                s.latency=n;s.tail=s.fx->getTailLengthSeconds();
            }
        }
        report();
    }
    if(dirty.exchange(false))updateHostDisplay(AudioProcessor::ChangeDetails{}.withNonParameterStateChanged(true));
    auto file=directory.getChildFile(id+".cmd");
    if(file.existsAsFile()){
        const auto cmd=file.getSize()<16384?JSON::parse(file):var();
        file.deleteFile();
        const auto nonce=cmd["nonce"].toString();
        auto now=Time::currentTimeMillis();
        auto until=juce::int64(cmd["expiry"]);
        if(nonce.length()==32&&until>=now&&until-now<10000&&cmd["rack"].toString()==id){
            auto out=request(cmd);put(out,"nonce",nonce);
            writeJson(directory.getChildFile(id+".reply"),out);
        }
    }
    if(++ticks%6==1)writeJson(directory.getChildFile(id+".live"),status());
}
}

namespace cb {
struct Window final: DocumentWindow {
    Plugin& fx;
    Window(Plugin& p,AudioProcessorEditor* e):DocumentWindow(p.getName(),Colour(0xff171d25),DocumentWindow::closeButton),fx(p){
        setUsingNativeTitleBar(true);
        setContentNonOwned(e,true);
        setResizable(e->isResizable(),false);
        if(e->isResizable())setConstrainer(e->getConstrainer());
        centreWithSize(getWidth(),getHeight());setVisible(true);
    }
    void closeButtonPressed()override{setVisible(false);}
    ~Window()override{
        setVisible(false);setConstrainer(nullptr);
        auto* e=dynamic_cast<AudioProcessorEditor*>(getContentComponent());
        clearContentComponent();
        if(e){fx.editorBeingDeleted(e);delete e;}
    }
};
class Panel final:public AudioProcessorEditor,private Timer{
    Rack& rack;
    TextEditor label;
    TextButton preset{"Carica catena"},arm{"Controllo AI"};
    struct Row{TextButton choose{"Scegli"},edit{"Apri"},power{"Bypass"},up{"Su"},down{"Giu"},clear{"Rimuovi"},undo{"Annulla"};};
    Row rows[count];
    std::unique_ptr<FileChooser> chooser;
    std::unique_ptr<Window> win;
    int opened=-1;
    const Colour mint{0xff65e3c2},ink{0xfff2f6fc},sub{0xffa4b2c7},base{0xff10151c},card{0xff1a222e};
    void button(TextButton& b,int x,int y,int w,std::function<void()> action){
        addAndMakeVisible(b);b.setBounds(x,y,w,30);b.onClick=std::move(action);
        b.setColour(TextButton::buttonColourId,Colour(0xff283547));
        b.setColour(TextButton::textColourOffId,ink);
        b.setColour(TextButton::buttonOnColourId,mint);
        b.setColour(TextButton::textColourOnId,base);
    }
    void pick(int i){
        chooser=std::make_unique<FileChooser>("Scegli un effetto VST3",File("/Library/Audio/Plug-Ins/VST3"),"*.vst3",true,false,this);
        chooser->launchAsync(FileBrowserComponent::openMode|FileBrowserComponent::canSelectFiles,[self=Component::SafePointer<Panel>(this),i](const FileChooser& ch){
            if(!self)return;
            auto f=ch.getResult();if(!f.exists())return;
            auto s=self->rack.load(f);
            if(!s->fx){self->rack.notice=s->problem;return;}
            self->rack.replace(i,std::move(s));
            self->rack.notice="Caricato in bypass. Premi Bypass per attivare.";
        });
    }
    void show(int i){
        if(win && opened==i){win->setVisible(true);win->toFront(true);return;}
        win.reset();opened=-1;
        auto& fx=rack.slots[i]->fx;
        if(!fx)return;
        auto* ui=fx->createEditorIfNeeded();
        if(!ui)ui=new GenericAudioProcessorEditor(*fx);
        win=std::make_unique<Window>(*fx,ui);opened=i;
    }
    void timerCallback()override{
        if(!label.hasKeyboardFocus(true)&&label.getText()!=rack.label)label.setText(rack.label,false);
        arm.setToggleState(rack.armed,dontSendNotification);
        bool hasSlots=false;
        for(int i=0;i<count;i++){
            auto& row=rows[i];auto& s=*rack.slots[i];
            row.power.setToggleState(!s.bypass.load(),dontSendNotification);
            row.power.setButtonText(s.bypass.load()?"Bypass":"Attivo");
            row.power.setEnabled(s.fx!=nullptr);row.edit.setEnabled(s.fx!=nullptr);
            row.clear.setEnabled(s.desc.fileOrIdentifier.isNotEmpty());row.undo.setEnabled(s.hasUndo);
            hasSlots|=s.fx!=nullptr;
        }
        preset.setEnabled(!hasSlots);repaint();
    }
public:
    explicit Panel(Rack& r):AudioProcessorEditor(r),rack(r){
        setSize(806,502);setOpaque(true);
        rack.dismiss=[this]{win.reset();opened=-1;};
        addAndMakeVisible(label);label.setBounds(296,19,216,30);
        label.setInputRestrictions(64);label.setTextToShowWhenEmpty("Nome traccia",sub);
        label.setColour(TextEditor::backgroundColourId,card);
        label.onTextChange=[this]{const ScopedLock l(rack.management);rack.label=label.getText();rack.dirty=true;};
        button(preset,526,19,128,[this]{rack.preset();});
        button(arm,662,19,121,[this]{rack.armed=!rack.armed;rack.notice=rack.armed?"Modifiche abilitate per questo rack. Richiesta anche la modalita Control.":"Accesso AI in sola lettura.";});
        for(int i=0;i<count;++i){
            auto& row=rows[i];int y=144+i*111;
            button(row.power,45,y,84,[this,i]{auto& s=*rack.slots[i];s.bypass=!s.bypass.load();rack.dirty=true;});
            button(row.edit,136,y,84,[this,i]{show(i);});
            button(row.choose,227,y,84,[this,i]{pick(i);});
            button(row.undo,318,y,92,[this,i]{
                auto& s=*rack.slots[i];
                if(s.fx&&s.hasUndo){
                    s.fx->setStateInformation(s.undo.getData(),int(s.undo.getSize()));
                    s.bypass=s.undoOff;s.hasUndo=false;s.undo.reset();rack.dirty=true;
                }
            });
            button(row.up,539,y,49,[this,i]{if(i>0)rack.move(i,i-1);});row.up.setEnabled(i>0);
            button(row.down,593,y,49,[this,i]{if(i<count-1)rack.move(i,i+1);});row.down.setEnabled(i<count-1);
            button(row.clear,649,y,111,[this,i]{rack.replace(i,std::make_unique<Slot>());});
        }
        timerCallback();startTimer(300);
    }
    ~Panel()override{stopTimer();rack.dismiss=nullptr;win.reset();}
    void paint(Graphics& g)override{
        g.fillAll(base);
        auto text=[&](String s,int x,int y,int w,float size,Colour colour){
            g.setColour(colour);g.setFont(FontOptions(size));g.drawText(s,x,y,w,24,Justification::centredLeft);
        };
        text("Cubase Rack",24,21,195,24,ink);
        text(rack.id.substring(0,6),208,21,80,15,mint);
        text("VST3   /   "+String(rack.mainCh==2?"Stereo":"Mono")+"   /   "+String(rack.rate/1000.,1)+" kHz",25,55,430,14,sub);
        text("Latenza totale   "+String(rack.getLatencySamples())+" campioni",540,55,242,14,sub);
        for(int i=0;i<count;i++){
            auto& s=*rack.slots[i];int y=87+i*111;
            g.setColour(card);g.fillRoundedRectangle(23,y,760,102,12);
            text("0"+String(i+1),45,y+15,39,17,mint);
            text(s.desc.name.isEmpty()?defaults[i]:s.desc.name,86,y+14,325,19,s.fx?ink:sub);
            String state=s.problem.isNotEmpty()?s.problem:(!s.fx?"Proposta  /  "+tasks[i]:
             (s.ready?String(s.wide?"64 bit":"32 bit")+"   /   "+String(s.latency)+" campioni"+(s.inputs>rack.mainCh?"   /   SC":""):"In attesa di audio"));
            text(state,436,y+15,331,14,s.problem.isNotEmpty()?Colour(0xffffbd85):sub);
        }
        text(rack.notice.isNotEmpty()?rack.notice:"Carica catena cerca Pro-Q 4, Pro-C 2 e Pro-Q 4. Puoi scegliere altri effetti con Scegli.",24,425,760,15,ink);
        text("Le modifiche AI richiedono Control e Controllo AI. Carica gli effetti a trasporto fermo.",24,456,762,14,sub);
    }
};
AudioProcessorEditor* Rack::createEditor(){return new Panel(*this);}
}
AudioProcessor* JUCE_CALLTYPE createPluginFilter(){return new cb::Rack();}

