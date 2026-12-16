cmake_minimum_required(VERSION 3.22)
project(CubaseBridge VERSION 0.1.0 LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 17)
include(FetchContent)
FetchContent_Declare(JUCE URL https://codeload.github.com/juce-framework/JUCE/tar.gz/refs/tags/8.0.6
 URL_HASH SHA256=95752f8e8b37d802b4c10182bc757de7d88f0c8899e879afa8798589be306a11)
FetchContent_MakeAvailable(JUCE)
juce_add_plugin(Monitor COMPANY_NAME gio-dev-bio BUNDLE_ID io.github.gio-dev-bio.cubasemonitor
 PLUGIN_MANUFACTURER_CODE Gdbi PLUGIN_CODE CbM1 FORMATS VST3
 PRODUCT_NAME "Cubase Monitor")
target_sources(Monitor PRIVATE Monitor.cpp)
target_compile_definitions(Monitor PUBLIC JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 JUCE_VST3_CAN_REPLACE_VST2=0)
target_link_libraries(Monitor PRIVATE juce::juce_audio_processors juce::juce_dsp)
