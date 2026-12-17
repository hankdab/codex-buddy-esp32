#!/bin/sh
# Local logic only. Never connects to the board or sends a Codex task.
set -eu
cd "$(dirname "$0")/.."
mkdir -p .cache
python_bin="${PYTHON:-.venv/bin/python}"
"$python_bin" -m unittest discover -s tests -p 'test_*.py'
for test in gesture_test battery_test pad_test pad_replay quota_reset_test standby_test quick_link_test; do
  "${CC:-cc}" -std=c11 -Wall -Werror -fsanitize=address,undefined -Ifirmware/roundos/main "tests/$test.c" -o ".cache/$test"
  ".cache/$test" < tests/touch_trace.txt
done
(cd design/buddy && npm run build)
node tests/preview.test.cjs
