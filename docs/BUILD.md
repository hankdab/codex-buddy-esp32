# 从源码构建 Codex Buddy

[返回首页](../README.md) · [安装和更换形象](USAGE.md)

克隆后从仓库根目录执行命令。普通用户可以直接下载 [v0.9.6](https://github.com/hankdab/codex-buddy-esp32/releases/tag/v0.9.6) 中的固件与配套工具包，Mac 助手沿用 0.9.4。

## 固件

目标为 ESP32-S3，固件使用 ESP-IDF 5.5.5、LVGL 9.5.0 和微雪 1.75C BSP 3.0.0。先安装 ESP-IDF 并在当前终端载入对应环境。首次构建需获取依赖，版本记录在 `firmware/roundos/dependencies.lock`。编译所需的字形、天气时间表和桌宠图像已经包含在源码中。

```sh
sh tools/build_firmware.sh
```

通过 USB-C 连接开发板后，确认已备份数据，核对串口和板型。将下面的串口占位符换成实际设备。此命令会写入引导、分区表和应用。

```sh
idf.py -C firmware/roundos -p /dev/cu.usbmodemXXXX flash
```

构建输出的写入地址见 `firmware/roundos/build/flash_args`。从 0x0 开始的发布用合并 BIN 和 0x200000 的应用 BIN 不能互换。按本版配置合并时可以在 ESP-IDF 环境中执行以下命令。

```sh
cd firmware/roundos/build
python -m esptool --chip esp32s3 merge-bin -o CodexBuddy-full.bin \
  --flash-mode dio --flash-freq 80m --flash-size 32MB \
  0x0 bootloader/bootloader.bin 0x8000 partition_table/partition-table.bin 0x200000 roundos.bin
```

## 圆屏文字

0.9.4 的项目行使用 22 px、字重 500 的 Noto Sans SC，任务和提示行使用 28 px、字重 620 的 4 位灰度字形，颜色与顶部 Codex 对齐。常用提示之外的汉字回退到完整字库。短任务显示两行，长提示会独占一行，步骤数字太宽时改用百分比。图集和字体相互独立。

源码附带已生成的字库。仅在更换字重或加入新提示时需要重建。准备 Noto Sans SC 的可变字体文件、FontTools 4.69.1 和 PATH 中的 lv_font_conv 1.5.3，在仓库根目录执行 `python3 tools/build_buddy_font.py /字体路径/NotoSansSC.ttf`，再编译固件并检查应用分区余量。

## Mac 助手与测试

从仓库运行 `zsh 准备环境.command` 会准备虚拟环境、编译本机辅助程序并尝试连接开发板。已运行其他目录下的助手时请先从原窗口退出。每个副本的配对记录都放在自己的 `.cache` 目录里。不要上传该目录或其他本地数据。

日常语音通过本机 Codex App Server 的 `thread/queue/add` 送入目标对话，不改动原有审批和沙盒设置。绑定脚本读取当前 Codex 命令环境里的 `CODEX_THREAD_ID`，通过当前账户的 `thread/list` 校验项目归属，通过 `thread/queue/list` 验证队列可用。状态监看只读取本地会话事件。助手不写 Codex 的数据库或历史文件。相关接口随 CLI 版本变化，测试版本为 0.177.4。

0.9.4 默认跟随 Codex 主窗口最近保存的本地对话。蓝牙连接时每 0.4 秒检查 `CODEX_HOME` 下 `.codex-global-state.sqlite` 和 WAL 的文件信息。文件变化时，仅查询当前内容所属账号和对应的 `desktop-last-route-v1`，仅接受标准的 `/local/<UUID>`。这项桌面端内部数据的格式可能变化。助手会核对本地会话、项目和队列，缺少有效记录时暂停语音。首个音频包和入队前会重新读取选择，记录无法确认时不发送。自动跟随不改写绑定。使用 `--manual` 可关闭读取。

默认模式下，圆屏连上蓝牙后才开始同步。助手按需启动自己的 Codex 子进程，最后一次请求结束约 6 秒后释放。已绑定的对话平时每 3 分钟复查一次归属，切换项目、重新绑定和发送语音时会重新核对。进度仍从本地文件增量读取，任务执行期间约每 0.4 秒检查一次，空闲时约每秒一次。首次读取从文件末尾查找最近一次任务，切回原项目的同一对话会沿用读取位置。断开后暂停同步。双指进入触控板才启动 RoundPad，退出后关闭。独立语音模式和诊断模式在执行任务时仍需保留自己的 Codex 连接。

助手选择剩余百分比较低的有效额度，使用同一条记录的 `resetsAt` 计算剩余分钟。蓝牙状态包 Q 的第 18 字节（从 0 开始计数）中，标志位 `0x02` 表示偏移 4 的小端 16 位数值为剩余分钟。`0x01` 仍表示语音就绪。旧助手没有设置倒计时标志，新固件会隐藏时间前缀。

只想跑测试时，在普通终端使用下面的命令。前端预览需要 Node.js 22.15+ 和 npm，原生测试需要 Clang。测试不会向真实项目提交语音任务。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r buddy/requirements.txt
npm ci --prefix design/buddy
sh tools/test_offline.sh
```

如需运行语音编解码回环测试，先在有 Tingting 声音和 FFmpeg 的 Mac 上执行 `sh tools/buddy_fixture.sh`。缺少样例时该项跳过。已加载 ESP-IDF 环境后可额外运行 `sh tools/test_native_receiver.sh`。

## 本地预览和资源

```sh
npm ci --prefix design/buddy
npm run build --prefix design/buddy
open output/codex/preview.html
```

默认预览读取固件内的 RGB565 与透明度图层，无需私人原始图集。上下滑动切换示例项目，长按桌宠模拟录音，长按顶部 Codex 打开蓝牙面板。预览只使用示例数据，不会切换电脑或圆屏的蓝牙，也不会访问话筒、控制鼠标或发送真实指令。

修改 `design/buddy/weather.cjs` 之后，运行 `npm run build:weather --prefix design/buddy`。它会保留现有的 41 帧桌宠、标题和触控板图形，重建天气、录音反馈和预览。重新编译固件后再烧录。天气时序包含五种场景，每种 64 帧，每帧 125 毫秒。录音预览使用示例音量，实机读取话筒峰值。

从 0.9.5 起，圆屏默认在最后一次触摸 5 分钟后关闭显示，保留 BLE、触摸识别和任务提示音。按下到完全抬起的首次唤醒手势不会传给桌宠、触控板或设置。调试时可以读取圆屏状态中的 `asleep` 字段，1 代表已关闭显示，0 代表已开启。它只反映屏幕状态，不能用于估算剩余续航。

0.9.6 可在桌宠页面按住顶部 Codex 约 0.8 秒，松手后单独点开关。这个操作和设置页共用蓝牙状态。见 `firmware/roundos/main/quick_link.h` 和 `tests/quick_link_test.c`。

如果正在制作自己的固件，请把合规的 8 × 9 PNG 图集放在 `design/buddy/private/hab.png`，然后执行 `npm run build:custom --prefix design/buddy`。这会重新生成动画、天气和图像描述文件，需再次编译并检查 8 MiB 应用分区是否足够。预览字体和字形因系统而异。只想更换 v0.9.6 的动画时，可按[使用说明](USAGE.md)使用免编译换装工具。

图标资源使用 `node design/roundpad/build.cjs` 和 `node tools/build_board_images.cjs` 生成。重新编译或签名 RoundPad 后，Mac 可能要求重新授权。
