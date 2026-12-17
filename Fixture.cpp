#include <juce_audio_processors/juce_audio_processors.h>
using namespace juce;
struct Probe final:AudioProcessor {
    AudioParameterFloat *gain;
    double line[2][37]{};
    int pos=0;
    Probe():AudioProcessor(BusesProperties().withInput("Input",AudioChannelSet::stereo(),true)
        .withInput("SC",AudioChannelSet::stereo(),false).withOutput("Out",AudioChannelSet::stereo(),true)){
        addParameter(gain=new AudioParameterFloat(ParameterID("gain",1),"Gain",0.f,1.f,.5f));
        setLatencySamples(37);
    }
    bool isBusesLayoutSupported(const BusesLayout& l)const override{
        return l.getMainInputChannelSet()==l.getMainOutputChannelSet()&&l.getMainInputChannels()<=2&&l.getMainInputChannels()>0;
    }
    void prepareToPlay(double,int)override{reset();}
    void reset()override{pos=0;for(auto& channel:line)for(auto& v:channel)v=0;}
    void releaseResources()override{}
    template<typename T>void run(AudioBuffer<T>& b){
        const int n=getMainBusNumInputChannels();
        for(int i=0;i<b.getNumSamples();i++){
            for(int c=0;c<n;c++){
                double x=b.getSample(c,i)*gain->get();
                if(getTotalNumInputChannels()>=2*n)x+=b.getSample(c+n,i);
                b.setSample(c,i,T(line[c][pos]));line[c][pos]=x;
            }
            pos=(pos+1)%37;
        }
    }
    bool supportsDoublePrecisionProcessing()const override{return true;}
    void processBlock(AudioBuffer<float>& b,MidiBuffer&)override{run(b);}
    void processBlock(AudioBuffer<double>& b,MidiBuffer&)override{run(b);}
    const String getName()const override{return "CB Probe";}
    double getTailLengthSeconds()const override{return 0;}
    bool acceptsMidi()const override{return false;}
    bool producesMidi()const override{return false;}
    int getNumPrograms()override{return 1;}
    int getCurrentProgram()override{return 0;}
    void setCurrentProgram(int)override{}
    const String getProgramName(int)override{return {};}
    void changeProgramName(int,const String&)override{}
    bool hasEditor()const override{return true;}
    AudioProcessorEditor* createEditor()override{return new GenericAudioProcessorEditor(*this);}
    void getStateInformation(MemoryBlock& b)override{MemoryOutputStream(b,false).writeFloat(gain->get());}
    void setStateInformation(const void* p,int n)override{if(n==4)*gain=MemoryInputStream(p,4,false).readFloat();}
};
AudioProcessor* JUCE_CALLTYPE createPluginFilter(){return new Probe();}
