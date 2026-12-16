#include "Meter.h"
#include <cassert>
#include <iostream>
int main(){
    Frame f;
    assert(analyse(f).peak==-120 && analyse(f).corr==0);
    for(int i=0;i<Frame::N;i++) f.l[i]=f.r[i]=.5*std::sin(i*6.283185307179586/64);
    auto a=analyse(f);
    assert(std::abs(a.peak+6.0206)<.001 && std::abs(a.rms+9.0309)<.001 && a.corr>.99999);
    for(auto& x:f.r)x=-x;
    assert(analyse(f).corr<-.99999);
    std::cout<<"DSP OK\n";
}
