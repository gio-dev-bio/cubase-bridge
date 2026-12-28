#pragma once
#include "Tonal.h"
#include <juce_audio_formats/juce_audio_formats.h>

// Owned by the editor. The worker never accesses processor or UI state.
class ReferenceReader final : public juce::Thread {
public:
  ReferenceReader() : Thread("Balance reference analysis") {}
  ~ReferenceReader() override { stopThread(-1); }
  juce::File source;
  Profile result{};
  double from=0,to=0;
  juce::String error;
  std::atomic<int> progress{0};
  std::atomic<bool> done{false};
  void run() override {
    try {
      error = analyseFile();
    } catch (...) {
      error = "Reference could not be decoded.";
    }
    done.store(true);
  }

private:
  juce::String analyseFile() {
    juce::AudioFormatManager formats;
    formats.registerBasicFormats();
    std::unique_ptr<juce::AudioFormatReader> reader(
        formats.createReaderFor(source));
    if (!reader || reader->numChannels < 1 || reader->numChannels > 2)
      return "Choose a mono or stereo WAV / AIFF.";
    double sr = reader->sampleRate;
    if (!std::isfinite(sr) || sr < 40000 || sr > 192000)
      return "Use a reference between 40 and 192 kHz.";
    if (reader->lengthInSamples > sr * 1200)
      return "Choose a reference shorter than 20 minutes.";
    constexpr int n = Frame::N;
    auto begin=juce::int64(from*sr);
    auto end=to>0 ? std::min(reader->lengthInSamples,juce::int64(to*sr)) : reader->lengthInSamples;
    if(begin<0 || end-begin<3*sr) return "Choose at least three seconds.";
    auto count=(end-begin)/n;
    TonalBank bank;
    juce::AudioBuffer<float> audio(int(reader->numChannels),n);
    Profile sum{};
    int active = 0;
    for (juce::int64 block = 0; block < count; ++block) {
      if (threadShouldExit())
        return "Cancelled";
      if (!reader->read(audio.getArrayOfWritePointers(), audio.getNumChannels(),
                        begin + block * n, n))
        return "Could not read the entire file.";
      progress = int(100 * (block + 1) / count);
      for(int ch=0;ch<audio.getNumChannels();++ch)
        for(int i=0;i<n;++i) {
          float x=audio.getSample(ch,i);
          if(!std::isfinite(x)||std::abs(x)>1000) return "Invalid samples.";
        }
      Profile energy{};
      if(bank.push(audio.getReadPointer(0),reader->numChannels==2 ?
          audio.getReadPointer(1):nullptr,sr,energy)) {
        ++active;
        for(int j=0;j<10;++j) sum[j]+=energy[j];
      }
    }
    if(!active || (active+(sr>64000?7:3))*n<sr*3-n) return "Need three seconds of active audio.";
    result=relativeDb(sum);
    return {};
  }
};

