#define RACK_CHECK 1
#include "Rack.cpp"
#include <iostream>
using namespace cb;
#define VERIFY(condition) do{if(!(condition)){std::cerr<<"FAIL line "<<__LINE__<<": " #condition <<std::endl;std::exit(1);}}while(false)
template<class T> void impulse(Rack& r,double gain,int latency,bool side=false){
    r.reset();MidiBuffer midi;
    for(int k=0;k<8;++k){
        AudioBuffer<T> b(side?4:r.getMainBusNumInputChannels(),63);b.clear();
        if(k==0){b.setSample(0,0,T(.75));if(side)b.setSample(2,0,T(.25));}
        r.processBlock(b,midi);
        for(int i=0;i<b.getNumSamples();i++){
            double expected=(i+63*k==latency)?gain:0.;
            if(std::abs(double(b.getSample(0,i))-expected)>1e-7)
                std::cerr<<i+63*k<<" expected "<<expected<<" got "<<b.getSample(0,i)<<std::endl;
            VERIFY(std::abs(double(b.getSample(0,i))-expected)<1e-7);
        }
    }
}
int main(int argc,char** argv){
    ScopedJuceInitialiser_GUI gui;
    VERIFY(argc==3);
    const auto probe=File::getCurrentWorkingDirectory().getChildFile(argv[1]);
    const auto rack=File::getCurrentWorkingDirectory().getChildFile(argv[2]);
    VST3PluginFormat loader;OwnedArray<PluginDescription> types;
    loader.findAllTypesForFile(types,rack.getFullPathName());
    VERIFY(types.size()==1);
    auto outer=loader.createInstanceFromDescription(*types[0],48000,64);
    VERIFY(outer!=nullptr);
    outer->prepareToPlay(48000,64);
    AudioBuffer<float> signal(2,64);signal.clear();signal.setSample(0,17,.3125f);MidiBuffer midi;
    outer->processBlock(signal,midi);
    VERIFY(signal.getSample(0,17)==.3125f);outer->releaseResources();
    for(double rate:{44100.,48000.,96000.,192000.}){
        Rack r;r.prepareToPlay(rate,64);
        impulse<float>(r,.75,0);
        for(int i=0;i<3;i++){
            auto slot=r.load(probe);if(!slot->fx)std::cerr<<slot->problem<<std::endl;VERIFY(slot->fx);slot->bypass=false;r.replace(i,std::move(slot));
        }
        VERIFY(r.getLatencySamples()==111);
        impulse<float>(r,.09375,111);
        r.slots[1]->bypass=true;
        impulse<float>(r,.1875,111);
        r.slots[1]->bypass=false;
        auto& fx=*r.slots[0]->fx;
        auto* p=fx.getHostedParameter(0);VERIFY(p&&p->getName(80)=="Gain");
        auto cmd=object();put(cmd,"action","edit");put(cmd,"slot",1);put(cmd,"token",r.slots[0]->token);
        auto e=object();put(e,"id",p->getParameterID());put(e,"expected",.5);put(e,"value",.25);
        put(cmd,"changes",Array<var>{e});put(cmd,"apply",true);
        VERIFY(r.request(cmd).hasProperty("error"));
        r.armed=true;VERIFY(!r.request(cmd).hasProperty("error"));
        VERIFY(r.request(cmd).hasProperty("error"));
        impulse<float>(r,.046875,111);
        MemoryBlock saved;r.getStateInformation(saved);
        put(cmd,"action","undo");VERIFY(!r.request(cmd).hasProperty("error"));
        impulse<float>(r,.09375,111);
        Rack recalled;recalled.setStateInformation(saved.getData(),int(saved.getSize()));
        recalled.setProcessingPrecision(AudioProcessor::doublePrecision);
        recalled.prepareToPlay(rate,64);
        VERIFY(recalled.slots[0]->wide);
        impulse<double>(recalled,.046875,111);
        recalled.releaseResources();
        r.releaseResources();
        std::cout<<"Audio, latency, bypass and recall OK at "<<rate<<std::endl;
    }
    Rack side;
    auto layout=side.getBusesLayout();layout.inputBuses.getReference(1)=AudioChannelSet::stereo();
    VERIFY(side.setBusesLayout(layout));
    side.prepareToPlay(48000,128);
    auto slot=side.load(probe);slot->bypass=false;side.replace(0,std::move(slot));
    VERIFY(side.slots[0]->inputs==4);
    impulse<float>(side,.625,37,true);side.releaseResources();
    Rack ui;
    ui.prepareToPlay(48000,512);
    auto* panel=ui.createEditorIfNeeded();VERIFY(panel);
    Image preview=panel->createComponentSnapshot(panel->getLocalBounds());
    File output=File::getCurrentWorkingDirectory().getChildFile("Rack.png");
    FileOutputStream stream(output);VERIFY(PNGImageFormat().writeImageToStream(preview,stream));
    ui.editorBeingDeleted(panel);delete panel;
    ui.releaseResources();
    std::cout<<"Sidechain and editor OK"<<std::endl;
}
