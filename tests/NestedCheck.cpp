#include "Rack.cpp"
#include <iostream>
using namespace cb;
#define MUST(x) do{if(!(x))throw std::runtime_error("check failed: " #x);}while(false)
int main(int argc,char** argv){
    ScopedJuceInitialiser_GUI gui;
    MUST(argc==3);
    auto fixture=File::getCurrentWorkingDirectory().getChildFile(argv[1]);
    auto binary=File::getCurrentWorkingDirectory().getChildFile(argv[2]);
    VST3PluginFormat fmt;OwnedArray<PluginDescription> types;
    fmt.findAllTypesForFile(types,binary.getFullPathName());
    MUST(types.size()==1);
    Rack maker;
    maker.prepareToPlay(48000,512);
    for(int i=0;i<3;i++){
        auto slot=maker.load(fixture);
        MUST(slot->fx);
        slot->bypass=false;
        maker.replace(i,std::move(slot));
    }
    MemoryBlock state,outerState;
    maker.getStateInformation(state);
    XmlElement root("VST3PluginState");
    root.createNewChildElement("IComponent")->addTextElement(state.toBase64Encoding());
    AudioProcessor::copyXmlToBinary(root,outerState);
    for(int i=0;i<2;i++){
        auto outer=fmt.createInstanceFromDescription(*types[0],48000,512);
        MUST(outer);
        outer->setStateInformation(outerState.getData(),int(outerState.getSize()));
        outer->prepareToPlay(48000,512);
        MUST(outer->getLatencySamples()==111);
        AudioBuffer<float> signal(2,512);
        signal.clear();signal.setSample(0,0,.75f);
        MidiBuffer midi;
        outer->processBlock(signal,midi);
        std::cout<<"Nested test "<<i<<": latency "<<outer->getLatencySamples()<<"; amplitude "<<signal.getSample(0,111)<<std::endl;
        for(int p=0;p<512;p++)MUST(signal.getSample(0,p)==(p==111?.09375f:0.f));
        outer->getStateInformation(outerState);
        outer->releaseResources();
    }
}
