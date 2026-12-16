#pragma once
#include "Analysis.h"
#include <juce_audio_formats/juce_audio_formats.h>

// Owned by the editor. The worker never accesses processor or UI state.
class ReferenceReader final : public juce::Thread {
public:
  ReferenceReader() : Thread("Balance reference analysis") {}
  ~ReferenceReader() override { stopThread(-1); }
  juce::File source;
  Profile result{};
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
    auto count = reader->lengthInSamples / n;
    juce::dsp::FFT fft(13);
    juce::dsp::WindowingFunction<float> window(
        n, juce::dsp::WindowingFunction<float>::hann);
    juce::AudioBuffer<float> audio(int(reader->numChannels), n);
    std::vector<float> work(n * 2);
    Profile sum{};
    int active = 0;
    for (juce::int64 block = 0; block < count; ++block) {
      if (threadShouldExit())
        return "Cancelled";
      if (!reader->read(audio.getArrayOfWritePointers(), audio.getNumChannels(),
                        block * n, n))
        return "Could not read the entire file.";
      progress = int(100 * (block + 1) / count);
      double rms = 0;
      Profile energy{};
      double total = 0;
      for (int ch = 0; ch < audio.getNumChannels(); ++ch) {
        auto *p = audio.getReadPointer(ch);
        for (int j = 0; j < n; ++j) {
          if (!std::isfinite(p[j]) || std::abs(p[j]) > 1000.f)
            return "Invalid samples.";
          rms += double(p[j]) * p[j];
          work[j] = p[j];
        }
        window.multiplyWithWindowingTable(work.data(), n);
        fft.performRealOnlyForwardTransform(work.data(), true);
        for (int k = 1; k < n / 2; ++k) {
          double hz = k * sr / n;
          int band = bandIndex(hz);
          if (band < 0)
            continue;
          double power =
              std::norm(std::complex<float>(work[2 * k], work[2 * k + 1]));
          energy[band] += power;
          total += power;
        }
      }
      if (rms <= 1.e-6 * n * audio.getNumChannels() || total <= 0)
        continue;
      ++active;
      for (int j = 0; j < 10; j++)
        sum[j] += energy[j] / total;
    }
    if (active * n < sr * 3)
      return "Need at least three seconds of active audio.";
    for (int j = 0; j < 10; j++)
      result[j] = db(std::sqrt(sum[j] / active));
    return {};
  }
};
