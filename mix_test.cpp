#include "MonitorMix.h"
#include <cassert>
#include <array>
int main(){
  using W=MonitorMix::Word;
  for(double sr:{44100.,48000.,88200.,96000.}){
    MixRamp ramp;
    std::array<float,4096> a,b;
    a.fill(.5f);b.fill(-.25f);
    ramp.process(a.data(),b.data(),4096,0,sr);
    assert(a[0]==.5f && b.back()==-.25f);
    W trim=30|(W(1000)<<12);
    ramp.process(a.data(),b.data(),4096,trim,sr);
    assert(std::abs(a.back()-.5*MonitorMix::gain(-3))<1e-6);
    a.fill(.5f);
    ramp.process(a.data(),nullptr,4096,0,sr);
    assert(a.back()==.5f);
    MonitorMix eq;
    eq.set(trim|W(30<<7)|(W(1)<<31),sr);
    double sum=0,base=0;
    for(int i=0;i<sr;++i){
      double x=.5*std::sin(6283.185307179586*i/sr);
      auto y=eq.tick(x,x);
      if(i>sr/2){sum+=y.l*y.l;base+=x*x;}
    }
    assert(std::abs(10*std::log10(sum/base)+6)<.01);
    assert(!MonitorMix::valid(W(3)<<31|trim));
  }
}
