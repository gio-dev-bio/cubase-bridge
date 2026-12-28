#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>

struct MonitorMix {
  using Word=std::uint64_t;
  struct Bell {
    double b0=1,b1=0,b2=0,a1=0,a2=0,u=0,v=0;
    void configure(double hz,double cut,double rate) {
      double w=6.283185307179586*hz/rate,A=std::pow(10.,-cut/40);
      double alpha=std::sin(w)/2.7,d=1+alpha/A;
      b0=(1+alpha*A)/d; b1=a1=-2*std::cos(w)/d;
      b2=(1-alpha*A)/d; a2=(1-alpha/A)/d;
    }
    double tick(double x) {
      double y=b0*x+u;
      u=b1*x-a1*y+v; v=b2*x-a2*y;
      return y;
    }
  } eq[2];
  static bool valid(Word w) {
    if(!w) return true;
    unsigned hz=(w>>12)&16383;
    return !(w>>49) && (w&127)<=90 && ((w>>7)&31)<=30 &&
      hz>=30 && hz<=12000 && ((w>>26)&31)<=30 &&
      ((w>>31)&3)<3 && ((w>>33)&63)<=60;
  }
  static double gain(double d){return std::pow(10.,d/20);}
  static double ms(Word n){return (n&31)?gain((int(n&31)-16)*.1):1.;}
  double trim=1,mid=1,side=1,low=0,threshold=0,lp=0,coeff=0,env=0,attack=0,release=0;
  struct Audio { double l,r; };
  void set(Word w,double sr) {
    *this=MonitorMix{};
    if(!valid(w)||!w) return;
    trim=gain((int(w&127)-60)*.1);
    mid=ms(w>>39);side=ms(w>>44);
    low=gain(-.1*((w>>33)&63))-1;
    coeff=1-std::exp(-6.283185307179586*120/sr);
    int th=(w>>26)&31;
    if(th) threshold=gain(-th);
    attack=1-std::exp(-1/(sr*.005)); release=1-std::exp(-1/(sr*.080));
    int path=(w>>31)&3;
    for(int i=0;i<2;++i)
      if((!path||path==i+1) && ((w>>7)&31))
        eq[i].configure((w>>12)&16383,.1*((w>>7)&31),sr);
  }
  Audio tick(double l,double r) {
    double m=eq[0].tick((l+r)*.5)*mid,s=eq[1].tick((l-r)*.5)*side;
    lp+=coeff*(s-lp);s+=low*lp;
    double peak=std::abs(m)+std::abs(s);
    env+=(peak-env)*(peak>env?attack:release);
    double g=trim;
    if(threshold>0 && env>threshold) g*=std::sqrt(threshold/env);
    return {(m+s)*g,(m-s)*g};
  }
};
struct MixRamp {
  MonitorMix oldMix,mix;
  MonitorMix::Word current=0;
  int remaining=0,length=1;
  void process(float *left,float *right,int n,MonitorMix::Word w,double rate) {
    if(w!=current) {
      oldMix=mix; current=w; mix.set(w,rate);
      length=remaining=std::max(1,int(rate*.015));
    }
    if(!remaining && !current) return;
    for(int i=0;i<n;++i) {
      double l=left[i],r=right?right[i]:l;
      auto y=mix.tick(l,r);
      if(remaining>0){
        auto x=oldMix.tick(l,r);
        double t=double(remaining--)/length;
        y.l+=(x.l-y.l)*t; y.r+=(x.r-y.r)*t;
      }
      left[i]=float(y.l);
      if(right) right[i]=float(y.r);
    }
  }
};
