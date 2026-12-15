#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
idf_root="${IDF_PATH:-$HOME/.espressif/frameworks/esp-idf-v5.5.5}"
mkdir -p .cache
cc -std=c11 -Wall -Wextra -Werror -Wno-deprecated-declarations -fsanitize=address,undefined -g \
  -Ifirmware/roundos/main -I"$idf_root/components/json/cJSON" \
  firmware/roundos/main/nav_core.c tests/nav_core_test.c \
  "$idf_root/components/json/cJSON/cJSON.c" -o .cache/nav_core_test
.cache/nav_core_test
