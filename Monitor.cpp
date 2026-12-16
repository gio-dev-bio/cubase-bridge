#include <juce_audio_processors/juce_audio_processors.h>
#include <juce_dsp/juce_dsp.h>
#include "Meter.h"

class Monitor final : public juce::AudioProcessor, private juce::Thread {
    const juce::StringArray roles{"Mix","Kick","Bass","Drums","Music","Voice","FX"};
    juce::AudioParameterChoice* role;
    juce::AbstractFifo queue{5};
    std::array<Frame,5> frames;
    unsigned seq=0;
    int pos=0, slot=-1;
    const juce::String id=juce::Uuid().toString();
public:
    Monitor(): AudioProcessor(BusesProperties().withInput("In",juce::AudioChannelSet::stereo(),true)
                          .withOutput("Out",juce::AudioChannelSet::stereo(),true)),
               Thread("cubase-bridge meters") {
        addParameter(role=new juce::AudioParameterChoice(juce::ParameterID{"role",1},"Bus",roles,0));
    }
    ~Monitor() override { stopThread(-1); }
    bool isBusesLayoutSupported(const BusesLayout& b) const override {
        auto s=b.getMainInputChannelSet();
        return s==b.getMainOutputChannelSet() &&
            (s==juce::AudioChannelSet::stereo() || s==juce::AudioChannelSet::mono());
    }
    void prepareToPlay(double,int) override {
        stopThread(-1); queue.reset(); pos=0; slot=-1; startThread();
    }
    void releaseResources() override { stopThread(-1); }
    void processBlock(juce::AudioBuffer<float>& b,juce::MidiBuffer&) override {
        if(!b.getNumChannels()) return;
        for(int off=0;off<b.getNumSamples();) {
            if(pos==0) {
                int count,second,rest;
                queue.prepareToWrite(1,slot,count,second,rest);
                if(!count) slot=-1;
            }
            int n=std::min(Frame::N-pos,b.getNumSamples()-off);
            if(slot>=0) {
                auto& f=frames[slot];
                std::copy_n(b.getReadPointer(0,off),n,f.l.data()+pos);
                std::copy_n(b.getReadPointer(b.getNumChannels()-1,off),n,f.r.data()+pos);
                f.rate=getSampleRate(); f.role=role->getIndex(); f.seq=seq;
            }
            pos+=n; off+=n;
            if(pos==Frame::N) {
                if(slot>=0) queue.finishedWrite(1);
                ++seq; pos=0;
            }
        }
    }
    void run() override {
        juce::DatagramSocket socket(false);
        juce::dsp::FFT fft(13);
        constexpr int N=Frame::N;
        juce::dsp::WindowingFunction<float> window(N,juce::dsp::WindowingFunction<float>::hann);
        while(!threadShouldExit()) {
            int i,n,j,m;
            queue.prepareToRead(1,i,n,j,m);
            if(!n){wait(12);continue;}
            auto& f=frames[i];
            auto s=analyse(f);
            std::array<float,2*N> buf{};
            std::array<double,5> bands{};
            for(auto* ch:{&f.l,&f.r}) {
                std::copy_n(ch->data(),N,buf.data());
                window.multiplyWithWindowingTable(buf.data(),N);
                fft.performFrequencyOnlyForwardTransform(buf.data(),true);
                for(int k=1;k<N/2;k++) {
                    double hz=k*f.rate/N;
                    if(hz<20 || hz>=20000) continue;
                    bands[hz<60?0:hz<120?1:hz<300?2:hz<4000?3:4]+=double(buf[k])*buf[k];
                }
            }
            auto* obj=new juce::DynamicObject();
            juce::var msg(obj);
            obj->setProperty("id",id); obj->setProperty("bus",roles[f.role]);
            obj->setProperty("seq",int(f.seq)); obj->setProperty("rate",f.rate);
            obj->setProperty("peak",s.peak); obj->setProperty("rms",s.rms);
            obj->setProperty("corr",s.corr);
            juce::Array<juce::var> energy;
            for(double v:bands) energy.add(db(std::sqrt(v/1.5)/N));
            obj->setProperty("bands",juce::var(energy));
            queue.finishedRead(1);
            auto packet=juce::JSON::toString(msg,true,5);
            socket.write("127.0.0.1",48761,packet.toRawUTF8(),int(packet.getNumBytesAsUTF8()));
        }
    }
    void getStateInformation(juce::MemoryBlock& b) override {
        juce::MemoryOutputStream(b,false).writeInt(role->getIndex());
    }
    void setStateInformation(const void* p,int n) override {
        if(n==4) *role=juce::jlimit(0,roles.size()-1,juce::MemoryInputStream(p,4,false).readInt());
    }
    bool hasEditor() const override{return true;}
    juce::AudioProcessorEditor* createEditor() override{return new juce::GenericAudioProcessorEditor(*this);}
    const juce::String getName() const override{return "Cubase Monitor";}
    double getTailLengthSeconds() const override{return 0;}
    bool acceptsMidi() const override{return false;}
    bool producesMidi() const override{return false;}
    int getNumPrograms() override{return 1;}
    int getCurrentProgram() override{return 0;}
    void setCurrentProgram(int) override{}
    const juce::String getProgramName(int) override{return {};}
    void changeProgramName(int,const juce::String&) override{}
};
juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter(){return new Monitor();}
