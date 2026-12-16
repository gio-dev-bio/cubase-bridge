#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
exec > >(tee "installazione.log") 2>&1
trap 'echo "Installazione interrotta. Vedi installazione.log"' ERR
xcode-select -p
PY="$(command -v python3.12 || command -v python3)"
"$PY" -c 'import sys; assert (3,10)<=sys.version_info[:2]<=(3,12), "Usa Python 3.10–3.12 (consigliato 3.12)"'
"$PY" -m venv .venv
source .venv/bin/activate
python -m pip install 'cmake>=3.25,<4' 'mcp==1.30.0' 'python-rtmidi==1.5.8'
c++ -std=c++17 test.cpp -o .venv/testDSP
.venv/testDSP
python test.py
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES="arm64;x86_64" -DCMAKE_OSX_DEPLOYMENT_TARGET=12.0
cmake --build build --config Release --target AnalysisChecks
./build/AnalysisChecks
cmake --build build --config Release --target Monitor_VST3 Balance_VST3 --parallel 3
dest="$HOME/Library/Audio/Plug-Ins/VST3"
mkdir -p "$dest"
for name in Monitor Balance; do
  plugin="build/${name}_artefacts/Release/VST3/Cubase $name.vst3"
  lipo "$plugin/Contents/MacOS/Cubase $name" -verify_arch arm64 x86_64
  mkdir -p "$plugin/Contents/Resources"
  cp docs/libebur128-LICENSE.txt "$plugin/Contents/Resources/"
  codesign --force --sign - "$plugin"
  codesign --verify --strict "$plugin"
  if [ -e "$dest/Cubase $name.vst3" ]; then
    echo "Plugin esistente conservato. Nuovo bundle in $plugin"
  else
    ditto "$plugin" "$dest/Cubase $name.vst3"
    echo "Installato Cubase $name"
  fi
done
