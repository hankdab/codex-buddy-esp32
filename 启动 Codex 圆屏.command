#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH"
mkdir -p .cache
if [[ ! -x .venv/bin/python ]]; then
  echo '缺少 Python 运行环境，请参阅 buddy/README.md'
  exit 1
fi
for item in Speech Approval Weather; do
  app=".cache/buddy-${item:l}"
  if [[ ! -x "$app" || "buddy/$item.swift" -nt "$app" ]]; then
    extra=()
    if [[ "$item" == Speech ]]; then extra=(-parse-as-library); fi
    swiftc "${extra[@]}" -module-cache-path .cache/swift-modules -O "buddy/$item.swift" -o "$app" || {
      if [[ "$item" == Weather ]]; then echo '天气模块不可用，保留主功能。'; else exit 1; fi
    }
  fi
done
sh tools/build_pad.sh || echo "RoundPad 编译失败，仍可使用语音。"
exec .venv/bin/python -u buddy/bridge.py "$@"
