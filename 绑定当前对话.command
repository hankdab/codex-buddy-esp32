#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ -z "${CODEX_THREAD_ID:-}" ]]; then
  echo '请把本文件拖到想接收语音的 Codex 对话，输入“运行这个脚本，把圆屏连到这里”。'
  exit 1
fi
if [[ ! -x .venv/bin/python ]]; then
  echo '请先在助手目录运行 zsh 准备环境.command'
  exit 1
fi
exec .venv/bin/python -u buddy/bridge.py --bind-current
