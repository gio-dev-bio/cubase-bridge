#define RACK_CHECK 1
#include "Rack.cpp"
#include <iostream>
static thread_local bool track=false;
static thread_local size_t allocations=0;
void* operator new(size_t s){if(track)allocations++;auto* p=std::malloc(s?s:1);if(!p)throw std::bad_alloc();return p;}
void* operator new[](size_t s){return ::operator new(s);}
void operator delete(void* p)noexcept{std::free(p);}
void operator delete[](void* p)noexcept{std::free(p);}
void operator delete(void* p,size_t)noexcept{std::free(p);}
void operator delete[](void* p,size_t)noexcept{std::free(p);}
int main(int argc,char** argv){
    ScopedJuceInitialiser_GUI gui;
    cb::Rack r;r.prepareToPlay(48000,512);
    for(int i=0;i<3;i++){
        auto s=r.load(File::getCurrentWorkingDirectory().getChildFile(argv[1]));
        if(!s->fx)return 2;
        s->bypass=false;r.replace(i,std::move(s));
    }
    MidiBuffer midi;
    for(int size:{32,64,128,256,512}){
        AudioBuffer<float> signal(2,size);
        signal.clear();signal.setSample(0,0,.4f);
        for(int i=0;i<32;++i)r.processBlock(signal,midi);
        allocations=0;track=true;
        for(int i=0;i<2000;++i){
            if(i%200==0)r.slots[1]->bypass=!r.slots[1]->bypass.load();
            r.processBlock(signal,midi);
        }
        track=false;
        std::cout<<"block size "<<size<<", new calls "<<allocations<<std::endl;
    }
    r.releaseResources();
}
