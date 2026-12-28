#define CB_MASTER 0
#define JucePlugin_Name "Cubase Monitor"
#include "Monitor.cpp"
#include <iostream>
int main(){
  juce::ScopedJuceInitialiser_GUI gui;
  Monitor processor;
  MonitorPanel panel(processor);
  panel.exerciseViews();
  std::cout<<"Monitor render checks OK"<<std::endl;
}
