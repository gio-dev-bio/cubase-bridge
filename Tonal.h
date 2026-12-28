#pragma once
#include "Analysis.h"
#include <juce_dsp/juce_dsp.h>
#include <numeric>
#include <vector>

struct TonalBank {
  static constexpr int hop=Frame::N, size=4*hop;
  static_assert(hop==8192);
  juce::dsp::FFT fine{15}, deep{16}, fast{13};
  std::vector<float> history[2],work;
  struct Bin {int lo,hi; double left,right;};
  struct Plan {
    int n;
    std::vector<float> window;
    std::vector<Bin> bins;
    explicit Plan(int length):n(length),window(n),bins(n/2) {
      for(int i=0;i<n;++i)
        window[i]=float((.5-.5*std::cos(6.283185307179586*i/n))/(n*std::sqrt(.375)));
    }
    void setup(double sr) {
      for(int k=0;k<n/2;++k) {
        double f=k*sr/n;
        int b=bandIndex(f);
        bins[k]={0,0,0,0};
        if(b<0) continue;
        double high=std::clamp((f-240.)/160.,0.,1.);
        double g=n==hop ? high*.25 : 1-high;
        bins[k]={b,b,g,0};
        for(int j=std::max(1,b);j<=std::min(b+1,9);++j) {
          double t=6*std::log2(f/edges[j])+.5;
          if(t<=0 || t>=1) continue;
          t=t*t*(3-2*t);
          bins[k]={j-1,j,g*(1-t),g*t};
          break;
        }
      }
    }
  };
  Plan low{size},extended{2*size},high{hop};
  int filled=0;
  double rate=0;
  bool stereo=false;
  TonalBank():work(4*size) {
    for(auto &v:history) v.resize(2*size);
  }
  void clear(){filled=0;}
  static void distribute(Profile &p,double f,double power) {
    int b=bandIndex(f);
    if(b<0) return;
    for(int j=1;j<10;++j) {
      double t=6*std::log2(f/edges[j])+.5;
      if(t<=0 || t>=1) continue;
      t=t*t*(3-2*t);
      p[j-1]+=power*(1-t);
      p[j]+=power*t;
      return;
    }
    p[b]+=power;
  }
  void transform(const float *src, const Plan &plan,Profile &p) {
    for(int i=0;i<plan.n;++i) work[i]=src[i]*plan.window[i];
    (plan.n==size?fine:(plan.n==hop?fast:deep)).performRealOnlyForwardTransform(work.data(),true);
    for(int k=1;k<plan.n/2;++k) {
      const auto &b=plan.bins[k];
      double re=work[2*k],im=work[2*k+1],e=re*re+im*im;
      p[b.lo]+=b.left*e;
      p[b.hi]+=b.right*e;
    }
  }
  bool push(const float *l,const float *r,double sr,Profile &p) {
    p={};
    if(rate!=sr || stereo!=(r!=nullptr)) {
      clear(); rate=sr; stereo=r!=nullptr;
      low.setup(sr); extended.setup(sr); high.setup(sr);
    }
    for(int ch=0;ch<(stereo?2:1);++ch) {
      auto &v=history[ch];
      std::move(v.begin()+hop,v.end(),v.begin());
      std::copy_n(ch?r:l,hop,v.end()-hop);
    }
    int frames=sr>64000 ? 8:4;
    if(filled<frames) ++filled;
    if(filled<frames) return false;
    for(int ch=0;ch<(stereo?2:1);++ch) {
      auto *v=history[ch].data()+(8-frames)*hop;
      transform(v,frames==8?extended:low,p);
      v+=(frames-4)*hop/2;
      for(int k:{9,11,13,15}) transform(v+k*hop/8,high,p);
    }
    if(stereo) for(auto &x:p) x*=.5;
    double sum=std::accumulate(p.begin(),p.end(),0.);
    if(!std::isfinite(sum) || sum<=5.e-7){p={};return false;}
    return true;
  }
};
