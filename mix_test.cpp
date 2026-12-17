#include "MixDSP.h"
#include <cassert>
#include <cstdio>
int main(){
  for(double sr:{44100.,48000.,96000.,192000.}){
    MixDSP m;
    float a[512],b[512],*p[]={a,b};
    auto pass=[&](unsigned v){
      m.target=v;
      for(int i=0;i<80;i++){
        for(int j=0;j<512;j++) a[j]=b[j]=float(std::sin(6.283185307179586*1000*(512*i+j)/sr));
        m.process(p,2,512);
        for(int j=0;j<512;j++)assert(a[j]==b[j] && std::isfinite(a[j]));
      }
      assert(m.applied==v);
      return *std::max_element(a,a+512);
    };
    m.prepare(sr);auto base=pass(0);
    assert(std::abs(pass(1000<<12)/base-.501187)<.001);
    assert(std::abs(pass((1000<<12)+(30<<7)+60)/base-.707946)<.001);
    assert(pass((1000<<12)+(14<<26)+60)<.85);
    assert(pass(0)==base);
    assert(!MixDSP::valid(0xffffffff));
  }
  puts("DSP OK");
}
