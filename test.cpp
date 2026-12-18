#include "Role.h"
#include <cassert>
#include <string>
int main(){
 for(int sr:{44100,48000,96000})for(int kind=0;kind<5;kind++){
    RoleDetector d;d.prepare(sr);double phase=0;
    for(int i=0;i<sr*9;i++){
        double t=double(i%(sr/2))/sr;
        double f=kind==1?48+105*exp(-t*37):kind==2?50+15*((i/(sr/2))%2):kind==3?900:60;
        phase+=6.283185307*f/sr;
        float x=kind==0?0:float(sin(phase)*(kind==1?exp(-t*14):1));
        d.feed(&x,1);
        if(i<sr*7)assert(!*d.name());
    }
    assert(std::string(d.name())==(kind==1?"Kick":kind==2?"Bass":""));
 }
}
