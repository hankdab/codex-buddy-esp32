#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
for item in python3 swiftc codex; do
  command -v "$item" >/dev/null || { echo "缺少 $item，请先查看使用说明.md";exit 1; }
done
python3 -c 'import sys; assert sys.version_info>=(3,11),"请安装 Python 3.11 或更高版本"'
python3 -m venv .venv
.venv/bin/python -m pip install -r buddy/requirements.txt
mkdir -p .cache
sh tools/build_pad.sh
echo "环境已准备好。首次运行会提示核对圆屏配对码。"
exec "./启动 Codex 圆屏.command"
