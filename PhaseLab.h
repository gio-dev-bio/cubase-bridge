#pragma once
#include "Compare.h"
#include <juce_dsp/juce_dsp.h>
#include <vector>
#include <deque>
#include <memory>
#include <limits>
#include <numeric>
namespace lab {
using Complex=std::complex<double>;
constexpr int N=Frame::N, K=256, H=64, S=8;
constexpr double tau=6.283185307179586;
inline double hzAt(double u){return 20*std::pow(1000.,u);}
struct Slice {
  std::array<float,H> level{};
  bool attack=false;
};
struct View : DisplayFrame {
  std::array<float,N> mono{};
  std::array<float,N/2> wide{};
  std::array<std::complex<float>,K> fine{};
  std::array<float,K> magnitude{};
  std::array<Slice,S> slices{};
  int length=0;
  bool ready=false;
};
struct Analyzer {
  juce::dsp::FFT small{11},normal{15},high{16};
  std::vector<float> left,right,tmp;
  int filled=0,role=-1,channels=0;
  double rate=0,previous=-120;
  long long next=-1;
  unsigned seq=0;
  Analyzer():left(8*N),right(8*N),tmp(16*N){}
  void reset(){filled=0;previous=-120;}
  void fft(const float* p,int n,juce::dsp::FFT& op){
    for(int i=0;i<n;++i)tmp[i]=float(p[i]*(1-std::cos(tau*i/n))/n);
    op.performRealOnlyForwardTransform(tmp.data(),true);
  }
  void push(const Frame& f,const Snapshot& snap,View& v){
    static_cast<DisplayFrame&>(v)=compact(snap);
    v.wide=snap.power;
    if(f.start!=next||f.seq!=seq||rate!=f.rate||role!=f.role||channels!=f.channels)reset();
    role=f.role;rate=f.rate;channels=f.channels;seq=f.seq+1;
    next=f.start<0?-1:f.start+N;
    const int n=rate>64000?8*N:4*N;
    v.length=n;
    if(filled==0) {
      std::fill(left.begin(),left.end(),0.f);
      std::fill(right.begin(),right.end(),0.f);
    }
    auto append=[n](auto& buf,const auto& src){
      std::move(buf.begin()+N,buf.begin()+n,buf.begin());
      std::copy_n(src.begin(),N,buf.begin()+n-N);
    };
    append(left,f.l);append(right,channels==1?f.l:f.r);
    for(int i=0;i<N;++i)v.mono[i]=.5f*(left[n-N+i]+right[n-N+i]);
    for(int t=0;t<S;++t){
      auto& sl=v.slices[t];
      double energy=0;
      for(auto* buf:{&left,&right}){
        auto* p=buf->data()+n-N+(t-1)*1024;
        for(int i=1024;i<2048;++i)energy+=p[i]*p[i];
        fft(p,2048,small);
        for(int k=1;k<1024;++k){
          const double step=rate/2048.;
          const double lo=std::max(20.,(k-.5)*step),hi=std::min(20000.,(k+.5)*step);
          if(hi<=lo)continue;
          const float power=(tmp[k*2]*tmp[k*2]+tmp[k*2+1]*tmp[k*2+1])/1.5f;
          int j=std::clamp(int(H*std::log(lo/20)/std::log(1000.)),0,H-1);
          for(;j<H;++j){
            double edge=hzAt((j+1.)/H);
            double width=std::min(hi,edge)-std::max(lo,hzAt(j/double(H)));
            if(width>0)sl.level[j]+=power*float(width/step);
            if(edge>=hi)break;
          }
        }
      }
      double level=db(std::sqrt(energy/2048));
      sl.attack=level>-58 && level-previous>6;
      previous=level;
      for(auto& x:sl.level)x=float(db(std::sqrt(x)));
    }
    filled=std::min(n,filled+N);
    if(filled<n)return;
    for(auto* buf:{&left,&right}){
      fft(buf->data(),n,n==4*N?normal:high);
      for(int k=1;k<K;++k){
        std::complex<float> c(tmp[2*k],tmp[2*k+1]);
        v.fine[k]+=c;
        v.magnitude[k]+=2*std::norm(c);
      }
    }
    v.ready=true;
  }
};
struct Bin {
  Complex cross{};
  double aa=0,bb=0;
  int count=0;
  void add(Complex a,Complex b){
    if(std::min(std::abs(a),std::abs(b))<.001)return;
    cross+=a*std::conj(b);aa+=std::norm(a);bb+=std::norm(b);++count;
  }
  double coherence()const{return std::clamp(std::norm(cross)/std::max(aa*bb,1.e-30),0.,1.);}
  bool reliable()const{return count>=5 && coherence()>=.72;}
  double angle()const{return reliable()?std::arg(cross)*360/tau:NAN;}
  double loss()const{
    return count?10*std::log10(std::max(1.e-9,1+2*cross.real()/(aa+bb))):NAN;
  }
};
struct Delay {int samples=0; double correlation=0; bool valid=false;};
inline Delay lag(const float* a,const float* b,int length,double sr){
  int radius=int(.012*sr);
  if(length<4*radius)return {};
  std::vector<double> scores(2*radius+1);
  double best=0;
  int off=0;
  for(int d=-radius;d<=radius;++d){
    double aa=0,bb=0,xy=0;
    for(int i=radius;i<length-radius;i+=4){
      double x=a[i],y=b[i-d];
      aa+=x*x;bb+=y*y;xy+=x*y;
    }
    double v=std::min(aa,bb)<length*1.e-7?0:xy/std::sqrt(aa*bb);
    scores[d+radius]=v;
    if(std::abs(v)>std::abs(best)){best=v;off=d;}
  }
  if(std::abs(best)<.78||std::abs(off)>=radius)return {};
  for(int i=-radius;i<=radius;++i)
    if(std::abs(i-off)>sr*.00075 && std::abs(scores[i+radius])>std::abs(best)-.08)return {};
  return {off,best,true};
}
struct Scope {
  std::vector<float> a,b;
  int trigger=0;
  double loss=NAN;
  Delay delay;
  bool locked=false;
  void build(const std::vector<float>& x,const std::vector<float>& y,double sr,int kick){
    locked=false; a.clear();b.clear();loss=NAN;delay={};
    int n=int(x.size()),width=int(sr*.180),pre=int(sr*.012);
    if(n<width||y.size()!=x.size())return;
    int start=n-width;
    if(kick){
      const auto& z=kick==1?x:y;
      int block=int(.003*sr);
      double peak=0;
      for(auto v:z)peak=std::max(peak,std::abs(double(v)));
      for(int i=n-width+pre;i>=pre;i-=block){
        double before=0,after=0;
        for(int j=0;j<block;++j){before+=z[i-j-1]*z[i-j-1];after+=z[i+j]*z[i+j];}
        if(after>std::max(1.e-6,peak*peak*.025)*block && after>before*4){
          start=i-pre;locked=true;break;
        }
      }
    }
    trigger=locked?pre:0;
    a.assign(x.begin()+start,x.begin()+start+width);
    b.assign(y.begin()+start,y.begin()+start+width);
    double aa=0,bb=0,sum=0;
    for(int i=0;i<width;++i){
      aa+=a[i]*a[i];bb+=b[i]*b[i];sum+=(a[i]+b[i])*(a[i]+b[i]);
    }
    if(std::min(aa,bb)>width*1.e-6)loss=10*std::log10(std::max(1.e-9,sum/(aa+bb)));
    delay=lag(a.data(),b.data(),width,sr);
  }
};
}
