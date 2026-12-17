#pragma once
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>

// One atomic word: trim in tenths of a dB (+60), bell cut in tenths,
// frequency in Hz, compressor threshold magnitude in dB. Zero is dry.
struct MixDSP {
  using Word = uint64_t;
  static_assert(std::atomic<Word>::is_always_lock_free);
  std::atomic<Word> target{0}, applied{0};
  static bool valid(Word v) {
    return v==0 || ((v&127)<=90 && ((v>>7)&31)<=30 &&
       ((v>>12)&16383)>=30 && ((v>>12)&16383)<=12000 && ((v>>26)&31)<=30 && ((v>>31)&3)<3 && ((v>>33)&63)<=60 && ((v>>39)&31)<=30 && ((v>>44)&31)<=30 && (v>>49)==0);
  }
  struct Path {
    double z1[2]{}, z2[2]{}, b0=1,b1=0,b2=0,a2=0,g=1,env=0,threshold=0;
    int route=0;
    double mid=1,side=1,lowGain=1,state=0,k=0;
    static double gainCode(Word v) {
      auto code=int(v&31); return !code?1:std::pow(10.,(code-16)/200.);
    }
    void set(Word v,double sr) {
      *this=Path{};
      if (!v) return;
      g=std::pow(10.,(int(v&127)-60)/200.);
      route=(v>>31)&3;
      mid=gainCode(v>>39);
      side=gainCode(v>>44);
      lowGain=std::pow(10.,-int((v>>33)&63)/200.);
      double t=std::tan(3.141592653589793*120./sr);
      k=t/(1+t);
      if ((v>>26)&31) threshold=std::pow(10.,-int((v>>26)&31)/20.);
      if (!((v>>7)&31)) return;
      double w=6.283185307179586*std::min(.44,((v>>12)&16383)/sr);
      double a=std::pow(10.,-int((v>>7)&31)/400.);
      double alpha=std::sin(w)/(2*1.35), d=1+alpha/a;
      b0=(1+alpha*a)/d; b1=-2*std::cos(w)/d;
      b2=(1-alpha*a)/d; a2=(1-alpha/a)/d;
    }
    void run(double *x,int n,double attack,double release) {
      if(n==2){
        double m=(x[0]+x[1])*.5, s=(x[0]-x[1])*.5;
        double delta=(s-state)*k, low=state+delta;
        state=low+delta;
        x[0]=m*mid; x[1]=(s+(lowGain-1)*low)*side;
      }
      double peak=0;
      for(int c=0;c<n;c++){
        if(route && route!=c+1)continue;
        double y=b0*x[c]+z1[c];
        z1[c]=b1*(x[c]-y)+z2[c]; z2[c]=b2*x[c]-a2*y;
        x[c]=y;
      }
      if(n==2){
        double m=x[0], s=x[1]; x[0]=m+s; x[1]=m-s;
      }
      for(int c=0;c<n;c++)peak=std::max(peak,std::abs(x[c]));
      double gain=g;
      if(threshold>0){
        env+=(peak-env)*(peak>env?attack:release);
        if(env>threshold) gain*=std::max(.707945784,std::sqrt(threshold/env));
      }
      for(int c=0;c<n;c++) x[c]*=gain;
    }
  } cur,next;
  double sr=44100,attack=0,release=0;
  int ramp=0,total=1;
  Word active=0, pending=0;
  void prepare(double rate) {
    sr=std::max(rate,8000.); total=int(sr*.04); ramp=0;
    attack=1-std::exp(-1/(.018*sr)); release=1-std::exp(-1/(.125*sr));
    active=target.load(); cur.set(active,sr); applied.store(active);
  }
  void process(float *const *p,int channels,int count) {
    const auto v=target.load();
    if(!ramp && v!=active){pending=v; next.set(v,sr);ramp=total;}
    if(!ramp && !active)return;
    for(int i=0;i<count;i++){
      double a[2]={},b[2]={};
      for(int c=0;c<channels;c++)a[c]=b[c]=p[c][i];
      cur.run(a,channels,attack,release);
      if(ramp){
        next.run(b,channels,attack,release);
        double t=1.-double(--ramp)/total;
        for(int c=0;c<channels;c++)a[c]+=(b[c]-a[c])*t;
        if(!ramp){cur=next;active=pending;applied.store(active);}
      }
      for(int c=0;c<channels;c++)p[c][i]=float(a[c]);
    }
  }
};
