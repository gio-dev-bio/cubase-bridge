#include "Reference.h"
#include <iostream>
#include <stdexcept>
static void check(bool valid,const char* message) {
  if(!valid) throw std::runtime_error(message);
}
int main(int argc,char** argv) {
  check(argc==2,"Pass the absolute directory containing the WAVs");
  juce::File root(juce::String::fromUTF8(argv[1]));
  Profile flat{};
  for(int rate:{44100,48000,88200,96000})
  for(auto name:{"Flat.wav","Sub6.wav","Kick43.wav","Pink.wav","Sweep.wav","Hits.wav"}) {
    ReferenceReader file;
    file.source=root.getChildFile(juce::String(rate)+"-"+name);
    check(file.startThread(),"Thread");
    check(file.waitForThreadToExit(30000),"Timeout");
    check(file.error.isEmpty(),"WAV import");
    juce::AudioFormatManager fm;
    fm.registerBasicFormats();
    std::unique_ptr<juce::AudioFormatReader> reader(fm.createReaderFor(file.source));
    check(reader && reader->sampleRate==rate,"Sample rate");
    Frame f;
    f.rate=reader->sampleRate;
    f.channels=int(reader->numChannels);
    Analysis live;
    Target settings;
    settings.loopAverage=true;
    settings.saved=file.result;
    settings.learned=true;
    Reading meter;
    Snapshot snapshot;
    TonalBank bank;
    for(int pass=0;pass<2;++pass) {
      bank.clear();
      for(f.start=0;f.start+Frame::N<=reader->lengthInSamples;f.start+=Frame::N) {
        float* dst[]={f.l.data(),f.r.data()};
        check(reader->read(dst,f.channels,f.start,Frame::N),"Frame read");
        for(auto &v:f.l) v*=.25f;
        for(auto &v:f.r) v*=.25f;
        snapshot.stats=analyse(f);
        Profile power{};
        bank.push(dst[0],f.channels==2?dst[1]:nullptr,f.rate,power);
        live.process(f,snapshot,meter,settings,&power,true);
        ++f.seq;
      }
      check(meter.tonalReady,"Warmup");
      double norm=0;
      for(double d:meter.tone) norm+=std::pow(10.,d/10.);
      check(std::abs(norm-1)<.00001,"Normalization");
      for(int i=0;i<10;++i)
        if(file.result[i]>-60)
          check(std::abs(meter.tone[i]-file.result[i])<.05,"File/live mismatch");
    }
    if(juce::String(name)=="Flat.wav") {
      flat=file.result;
      for(double d:flat) check(std::abs(d+10)<.05,"Flat response");
    } else if(juce::String(name)=="Sub6.wav") {
      check(std::abs(file.result[0]-file.result[1]-flat[0]+flat[1]-6)<.05,"Gain");
    } else if(juce::String(name)=="Kick43.wav") {
      check(std::pow(10.,file.result[0]/10)<.02,"43 Hz leakage");
    }
    std::cout<<rate<<" "<<name<<" OK\n";
  }
}
