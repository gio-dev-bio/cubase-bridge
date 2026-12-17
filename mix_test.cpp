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

struct MSChecks {
  MSChecks(){
    for(double rate:{44100.,48000.,96000.,192000.}){
      auto render=[&](uint64_t w,int sign,double hz){
        MixDSP m;
        m.target=w; m.prepare(rate);
        float a[512],b[512],*p[]={a,b};
        double energy=0,in=0;
        for(int i=0;i<80;i++){
          for(int j=0;j<512;j++){
            a[j]=float(std::sin(6.283185307179586*hz*(512*i+j)/rate)); b[j]=sign*a[j];
            if(i>=40)in+=a[j]*a[j];
          }
          m.process(p,2,512);
          for(int j=0;j<512;j++){
            assert(a[j]==sign*b[j]);
            if(i>=40)energy+=a[j]*a[j];
          }
        }
        return std::sqrt(energy/in);
      };
      uint64_t eq=(1000ULL<<12)+(30<<7)+60;
      for(int sign:{-1,1}){
        assert(std::abs(render(eq+(1ULL<<31),sign,1000)-(sign==1?.707946:1))<.001);
        assert(std::abs(render(eq+(2ULL<<31),sign,1000)-(sign==-1?.707946:1))<.001);
      }
      uint64_t shelf=(60ULL<<33)+(1000<<12)+60;
      assert(render(shelf,-1,35)<.59 && render(shelf,-1,5000)>.995);
      assert(std::abs(render(shelf,1,35)-1.)<.00001);
    }
  }
} msChecks;
