#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if ! command -v idf.py >/dev/null; then
    echo '请在已加载 ESP-IDF 5.5.5 环境的终端中运行。' >&2
    exit 1
fi
exec idf.py -C firmware/roundos -DIDF_TARGET=esp32s3 "$@" build
