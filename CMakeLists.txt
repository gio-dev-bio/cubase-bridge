cmake_minimum_required(VERSION 3.22)
project(CubaseBridge VERSION 0.4.0 LANGUAGES C CXX)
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

FetchContent_Declare(loudness
 URL https://codeload.github.com/jiixyj/libebur128/tar.gz/refs/tags/v1.2.6
 URL_HASH SHA256=baa7fc293a3d4651e244d8022ad03ab797ca3c2ad8442c43199afe8059faa613
 SOURCE_SUBDIR no_cmake)
FetchContent_MakeAvailable(loudness)
add_library(lufs STATIC ${loudness_SOURCE_DIR}/ebur128/ebur128.c)
target_include_directories(lufs PUBLIC ${loudness_SOURCE_DIR}/ebur128)
target_link_libraries(Monitor PRIVATE lufs)
target_compile_definitions(Monitor PRIVATE CB_MASTER=0)
juce_add_plugin(Balance COMPANY_NAME gio-dev-bio BUNDLE_ID io.github.gio-dev-bio.cubasebalance
 PLUGIN_MANUFACTURER_CODE Gdbi PLUGIN_CODE CbB1 FORMATS VST3 PRODUCT_NAME "Cubase Balance")
target_sources(Balance PRIVATE Monitor.cpp)
target_compile_definitions(Balance PRIVATE CB_MASTER=1 PUBLIC JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 JUCE_VST3_CAN_REPLACE_VST2=0)
target_link_libraries(Balance PRIVATE juce::juce_audio_formats lufs juce::juce_audio_processors juce::juce_dsp)

add_executable(AnalysisChecks EXCLUDE_FROM_ALL analysis_test.cpp)
target_link_libraries(AnalysisChecks PRIVATE lufs)
target_compile_options(AnalysisChecks PRIVATE -UNDEBUG)

juce_add_plugin(Rack VERSION 0.5.0 COMPANY_NAME gio-dev-bio BUNDLE_ID io.github.gio-dev-bio.cubaserack
 PLUGIN_MANUFACTURER_CODE Gdbi PLUGIN_CODE CbR1 FORMATS VST3 PRODUCT_NAME "Cubase Rack")
target_sources(Rack PRIVATE Rack.cpp)
target_compile_definitions(Rack PUBLIC JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 JUCE_PLUGINHOST_VST3=1 JUCE_VST3_CAN_REPLACE_VST2=0)
target_link_libraries(Rack PRIVATE juce::juce_audio_processors)

option(CB_TEST_RACK "Build the host verification harness" OFF)
if(CB_TEST_RACK)
  juce_add_plugin(Probe COMPANY_NAME gio-dev-bio BUNDLE_ID io.github.gio-dev-bio.cbprobe
    PLUGIN_MANUFACTURER_CODE Gdbi PLUGIN_CODE CbP1 FORMATS VST3 PRODUCT_NAME "CB Probe")
  target_sources(Probe PRIVATE Fixture.cpp)
  target_compile_definitions(Probe PUBLIC JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 JUCE_VST3_CAN_REPLACE_VST2=0)
  target_link_libraries(Probe PRIVATE juce::juce_audio_processors)
  juce_add_console_app(RackCheck PRODUCT_NAME "RackCheck")
  target_sources(RackCheck PRIVATE RackCheck.cpp)
  target_compile_definitions(RackCheck PRIVATE JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 JUCE_PLUGINHOST_VST3=1)
  target_link_libraries(RackCheck PRIVATE juce::juce_audio_processors)
endif()
