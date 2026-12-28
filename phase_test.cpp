#include "PhaseLab.h"
#include <iostream>
#include <random>
#include <stdexcept>
static void require(bool b,const char* msg){if(!b)throw std::runtime_error(msg);}
int main(){
  using namespace lab;
  Bin weak,drift,wrap;
  for(int j=0;j<20;++j){
    weak.add(.0001,1);
    drift.add(std::polar(1.,j*tau/10),1.);
    wrap.add(std::polar(1.,(j%2?179.:-179.)*tau/360),1.);
  }
  require(!weak.reliable()&&!drift.reliable(),"low confidence");
  require(std::abs(std::abs(wrap.angle())-180)<.01,"circular wrap");
  for(int sr:{44100,48000,88200,96000}){
    for(double deg:{0.,90.,-90.,180.}){
      Analyzer a,b;
      Snapshot snap;
      Frame x,y;
      x.rate=y.rate=sr;x.channels=y.channels=1;
      int len=sr>64000?65536:32768;
      Bin stat;
      for(int j=0;j<16;++j){
        x.start=y.start=j*N;x.seq=y.seq=j;
        for(int i=0;i<N;++i){
          double phase=tau*32*(j*N+i)/len;
          x.l[i]=float(.5*std::sin(phase+deg*tau/360));
          y.l[i]=float(.5*std::sin(phase));
        }
        View u,v;
        a.push(x,snap,u);b.push(y,snap,v);
        if(u.ready){
          if(sr==44100){
            for(int j=4;j<=8;++j)
              require(u.slices[3].level[j]>-60,"fractional low-band integration");
          }
          require(std::abs(u.magnitude[32]-.25)<.001,"amplitude");
          stat.add(u.fine[32],v.fine[32]);
        }
      }
      require(stat.reliable()&&std::abs(std::remainder(stat.angle()-deg,360.))<.05,"FFT angle");
      if(deg==180.)require(stat.loss()<-65,"null depth");
      if(deg==0.)require(std::abs(stat.loss()-3.0103)<.001,"power sum");
      if(std::abs(deg)==90.)require(std::abs(stat.loss())<.01,"quadrature");
    }
    std::vector<float>x(sr/4),y(sr/4);
    std::mt19937 rng(2);
    for(auto &v:y)v=float(int(rng()%2001)-1000)/2000;
    for(int d:{-79,0,131}){
      for(int i=0;i<int(x.size());++i)x[i]=i-d>=0 && i-d<int(y.size())?y[i-d]:0;
      auto r=lag(x.data(),y.data(),int(x.size()),sr);
      require(r.valid&&r.samples==d,"signed delay");
    }
    for(int i=0;i<int(y.size());++i)y[i]=float(std::sin(tau*43*i/sr));
    require(!lag(y.data(),y.data(),int(y.size()),sr).valid,"ambiguous tone");
    std::fill(y.begin(),y.end(),0);
    for(int i=sr/25;i<sr/25+sr/50;++i)y[i]=.3f;
    Scope scope;scope.build(y,y,sr,1);
    require(scope.locked&&std::abs(scope.loss-3.0103)<.001,"kick lock");
    std::cout<<sr<<" Hz phase, coherence, cancellation, trigger and delay OK\n";
  }
}
