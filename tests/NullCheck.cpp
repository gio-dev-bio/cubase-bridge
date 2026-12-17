#define RACK_CHECK 1
#include "Rack.cpp"
#include <iostream>
#include <random>
#include <chrono>
#include <stdexcept>
using namespace cb;
#define MUST(x) do{if(!(x))throw std::runtime_error("check failed: " #x);}while(false)

template<class T> void compare(const File& fixture,double fs,int channels,bool bypass){
    Rack rack;
    auto layout=rack.getBusesLayout();
    layout.inputBuses.getReference(0)=layout.outputBuses.getReference(0)=AudioChannelSet::canonicalChannelSet(channels);
    MUST(rack.setBusesLayout(layout));
    auto kind=sizeof(T)==8?AudioProcessor::doublePrecision:AudioProcessor::singlePrecision;
    rack.setProcessingPrecision(kind);
    rack.prepareToPlay(fs,512);
    auto slot=rack.load(fixture);MUST(slot->fx);
    slot->bypass=bypass;rack.replace(0,std::move(slot));
    auto direct=rack.load(fixture);MUST(direct->fx);
    direct->setup(fs,512,channels,0,sizeof(T)==8,false);
    MUST(direct->ready&&rack.slots[0]->ready);
    MUST(direct->latency==37&&rack.getLatencySamples()==37);
    std::mt19937 gen(4813);
    std::uniform_real_distribution<double> random(-.95,.95);
    double maxError=0;
    int64_t total=0;
    MidiBuffer empty;
    T dry[2][37]{};int pos=0;
    for(int pass=0;pass<140;pass++)for(int size:{1,7,17,31,64,127,256,511,512}){
        AudioBuffer<T> a(channels,size),b(channels,size);
        for(int i=0;i<size;i++){
            for(int c=0;c<channels;c++){
                auto x=T(random(gen));
                a.setSample(c,i,x);b.setSample(c,i,bypass?dry[c][pos]:x);
                dry[c][pos]=x;
            }
            pos=(pos+1)%37;
        }
        if(!bypass)direct->fx->processBlock(b,empty);
        rack.processBlock(a,empty);
        for(int c=0;c<channels;c++)for(int i=0;i<size;i++){
            const double diff=double(a.getSample(c,i))-b.getSample(c,i);
            MUST(std::isfinite(diff));maxError=std::max(maxError,std::abs(diff));
        }
        total+=channels*size;
    }
    std::cout<<fs<<" "<<channels<<"ch "<<sizeof(T)*8<<"bit "<<(bypass?"bypass":"active")<<" samples="<<total<<" max_abs="<<maxError<<std::endl;
    MUST(maxError==0.);
    rack.releaseResources();
}
int main(int argc,char** argv){
    ScopedJuceInitialiser_GUI gui;
    MUST(argc==2);
    auto fixture=File::getCurrentWorkingDirectory().getChildFile(argv[1]);
    for(auto fs:{44100.,48000.,96000.,192000.})for(int channels:{1,2})for(bool off:{false,true}){
        compare<float>(fixture,fs,channels,off);compare<double>(fixture,fs,channels,off);
    }
}
