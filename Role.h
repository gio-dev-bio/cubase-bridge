#pragma once
#include <atomic>
#include <cmath>
#include <algorithm>
struct RoleDetector {
    std::atomic<int> result{0};
    int frame=441,n=0,t=0,last=-100,events=0,kicks=0,held=0,changes=0,votes=0;
    double a=0,low=0,power=0,total=0,peak=0,early=0,late=0;
    double prev=0,period=0,ref=0,rate=44100;
    int since=0;
    void prepare(double sr){
        rate=std::max(8000.,sr); frame=int(rate*.01+.5); a=1-std::exp(-1256.637/rate);
        n=t=events=kicks=held=changes=votes=since=0;last=-100;
        low=power=total=peak=early=late=prev=period=ref=0;result.store(0);
    }
    const char* name()const {
        int r=result.load();return r==1?"Kick":r==2?"Bass":"";
    }
    template<class T> void feed(const T* data,int count) noexcept {
        for(int i=0;i<count;++i){
            double x=data[i];
            if(!std::isfinite(x)) x=0;
            double old=low;low+=a*(x-low);
            if(since<frame*10)++since;
            if(old<=0 && low>0){period=rate/since;since=0;}
            power+=low*low; total+=x*x;
            if(++n<frame)continue;
            double e=power/frame;
            bool active=e>1e-8 && power>total*.55 && period>=31 && period<=160 && since<frame*4;
            n=0;power=total=0;
            if(active && e>prev*4 && t-last>=25){
                last=t;peak=e;early=late=0;++events;
            }
            int age=t-last;
            if(active){
                peak=std::max(peak,e);
                if(age>=1 && age<=4)early=std::max(early,period);
                if(age>=7 && age<=12)late=period;
                if(age>=10 && e>peak*.1){
                    ++held;
                    if(ref>0 && std::abs(period/ref-1)>.07)++changes;
                    ref=period;
                }
            }
            if(age==20 && early>late*1.28 && late>=31 && e<peak*.14)++kicks;
            prev=e;
            if(++t==400){
                int vote=events>=4 && kicks>=4 && kicks*5>=events*4 ? 1 :
                    (held>=180 && changes>=2 && kicks==0 ? 2 : 0);
                if(vote)result.store(vote==votes?vote:0);
                else if(events || held)result.store(0);
                votes=vote;t=events=kicks=held=changes=0;last=-100;ref=0;
            }
        }
    }
};
