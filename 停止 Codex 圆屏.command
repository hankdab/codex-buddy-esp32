#!/bin/zsh
set -eu
cd "${0:A:h}"
if [[ -s .cache/buddy.lock ]]; then
  id=$(cat .cache/buddy.lock)
  if [[ "$id" == <-> && $(ps -p "$id" -o args=) == *'buddy/bridge.py'* && $(lsof -a -d cwd -Fn -p "$id" | grep '^n/' | cut -c2-) == "$PWD" ]]; then
    kill -INT "$id"
    echo '正在断开圆屏。'
    exit
  fi
fi
echo '本项目助手未运行。'
