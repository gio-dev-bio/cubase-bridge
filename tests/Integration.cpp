#define RACK_CHECK 1
#include "Rack.cpp"
#include <iostream>
using namespace cb;
struct Driver : Timer {
    Rack rack;
    AudioBuffer<float> signal{2,127};
    MidiBuffer midi;
    File level=File::getCurrentWorkingDirectory().getChildFile("probe-value.txt");
    int tick=0;
    explicit Driver(File path){
        rack.prepareToPlay(48000,127);
        auto s=rack.load(path);
        if(!s->fx)throw std::runtime_error(s->problem.toStdString());
        s->bypass=false;rack.replace(0,std::move(s));
        rack.label="Integration";rack.armed=true;
        startTimer(15);
    }
    void timerCallback()override{
        for(int i=0;i<8;i++){
            for(int c=0;c<2;++c)std::fill_n(signal.getWritePointer(c),127,1.f);
            rack.processBlock(signal,midi);
        }
        auto t=String(signal.getSample(0,126),6);
        if(level.loadFileAsString()!=t)level.replaceWithText(t);
        if(++tick>2000)MessageManager::getInstance()->stopDispatchLoop();
    }
};
int main(int argc,char** argv){
    ScopedJuceInitialiser_GUI gui;
    Driver driver(File::getCurrentWorkingDirectory().getChildFile(argv[1]));
    MessageManager::getInstance()->runDispatchLoop();
}
