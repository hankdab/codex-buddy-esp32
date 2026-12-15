#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p .cache
say -v Tingting -o .cache/buddy-voice.aiff '请只回复，连接测试成功。'
ffmpeg -loglevel error -i .cache/buddy-voice.aiff -ar 16000 -ac 1 -f s16le -y .cache/buddy-test.raw
clang -dynamiclib -O2 firmware/roundos/main/buddy_codec.c -o .cache/buddy-codec.dylib
