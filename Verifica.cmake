add_executable(VerificaWav EXCLUDE_FROM_ALL verifica_wav.cpp)
target_compile_definitions(VerificaWav PRIVATE JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0)
target_link_libraries(VerificaWav PRIVATE lufs juce::juce_dsp juce::juce_audio_formats)
add_test(NAME verifica_wav COMMAND VerificaWav "${CMAKE_CURRENT_SOURCE_DIR}/fixtures")
