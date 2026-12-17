# Codex Buddy

在微雪 **ESP32-S3-Touch-AMOLED-1.75C** 上养一只会报进度的桌宠。按住它说出下一步，松手发给 Mac 上的 Codex。两根手指静按一下，圆屏还能当触控板。

[下载 v0.9.4](https://github.com/hankdab/codex-buddy-esp32/releases/tag/v0.9.4) · [36 秒功能演示（旧版界面）](https://github.com/hankdab/codex-buddy-esp32/releases/download/v0.9.4/Codex-Buddy-1080p.mp4) · [安装与换装说明](docs/USAGE.md) · [开发指南](docs/BUILD.md)

![Codex Buddy 在雪景里显示桌宠、项目与进度](docs/cover.png)

## 上手前要准备什么

- 微雪 ESP32-S3-Touch-AMOLED-1.75C，32 MB Flash，USB-C 数据线。直接使用板载触摸屏、话筒和扬声器。
- 一台保持唤醒并开启蓝牙的 Mac，已安装并登录 Codex CLI。自动跟随需要 Mac 版 Codex 桌面应用。建议 macOS 26 或更新版本，准备 Xcode 26 或更新工具链、Python 3.11+ 和简体中文听写资源。
- Codex 运行在 Mac 上。开发板通过蓝牙同步任务、传送录音和触控手势。日常使用无需安装浏览器扩展。

| 下载 | 用途 |
| --- | --- |
| [首次安装 · 完整固件](https://github.com/hankdab/codex-buddy-esp32/releases/download/v0.9.4/CodexBuddy-0.9.4-1.75C-full.bin) | 写入地址 `0x0`，包含引导程序、分区表和应用 |
| [旧版升级 · 应用固件](https://github.com/hankdab/codex-buddy-esp32/releases/download/v0.9.4/CodexBuddy-0.9.4-1.75C-app-0x200000.bin) | 仅适用于已有本项目 0.9.0 分区表的 32 MB 圆屏，写入地址 `0x200000` |
| [Mac 助手与换装工具 ZIP](https://github.com/hankdab/codex-buddy-esp32/releases/download/v0.9.4/CodexBuddy-Mac-0.9.4.zip) | 包含助手源码、初始化脚本、说明和自定义动画工具 |
| [离线交互预览 HTML](https://github.com/hankdab/codex-buddy-esp32/releases/download/v0.9.4/CodexBuddy-preview.html) | 下载后在浏览器打开，使用示例数据模拟切换项目、语音和天气 |
| [SHA-256 校验值](https://github.com/hankdab/codex-buddy-esp32/releases/download/v0.9.4/SHA256SUMS.txt) | 核对下载文件 |

**v0.9.4 默认跟随 Mac 上选中的本地对话。** 已有 0.9.2 固件的用户只更新 Mac 助手就能使用自动跟随。要使用更清晰的字体和新排版，还需更新 0.9.4 固件。保留原目录的配对记录、手动绑定和 RoundPad.app。[查看升级步骤](docs/USAGE.md)

### 第一次连接

1. **先备份开发板上的程序和数据。** 将上面的完整合并 BIN 从地址 `0x0` 写入。它会覆盖原程序和分区表。自行编译得到的单独应用 `roundos.bin` 对应 `0x200000`，请勿混用。
2. 解压 Mac 助手，阅读脚本后在解压目录运行 `zsh 准备环境.command`。终端提示配对时，核对并输入圆屏上的四位数。
3. 保持助手窗口打开，在 Mac 的 Codex 主窗口选中已有本地项目对话。等圆屏出现项目名和对话简称，再按住桌宠说话，松手发送。可先试一句“请只回复连接成功”。

### 怎么发到我正在用的对话？

**自动跟随** 默认在启动和重连时读取桌面端最近保存的主页面。切换项目或在同一项目切换对话，圆屏会同步更新任务和语音目标。助手检测到录音或转写期间切换时会取消这次发送。多窗口、空白页或仅切换窗口焦点时记录可能滞后，发送前请核对圆屏。

**手动切换** 在圆屏上下滑动可临时选择项目，下一次在 Mac 切换聊天或蓝牙重连后恢复自动跟随。想始终用手动绑定，运行 `zsh "启动 Codex 圆屏.command" --manual`。同一项目有多条聊天时，将 `绑定当前对话.command` 拖到目标聊天里，让 Codex 运行。助手会分别记住每个项目的选择。

**语音会直接发送。** 录音通过蓝牙传到 Mac 做本地中文听写，只有转写文字提交给目标对话。指令可能使用账户额度、执行命令或修改文件。请留意同音字误识别，需要审批时在 Mac 核对。

## 圆屏怎么读

![工作、录音、完成三个界面示例](output/codex/preview.png)

- 外圈和左侧百分比显示剩余额度。若有多个有效额度窗口，显示剩余比例更低的一个。右侧为开发板电量。
- 使用 0.9.2 或更新的固件和助手时，百分比前的时间为该额度的重置倒计时。按天、小时、分钟向上取整，例如剩 5 天 21 小时显示 `6d`，剩 5 天显示 `5d`。未返回重置时间时只显示百分比。0.9.0 固件显示固定周期。
- 手动选择时，“开发板 1/46”表示当前项目叫“开发板”，在本次读取的 46 个项目中排第 1。项目数随 Mac 上的工作区而变化。
- 下方显示当前阶段和用时，有明确步骤时显示已完成步数，数字太长时改用百分比。任务成功结束可播放提示音，静音和音量在设备设置中调整。

新版的任务提示使用 28 像素半粗体，长提示单独居中。下图是 466 × 466 固件模拟画面，从左到右依次为旧版、新版任务和新版提示。

![圆屏字体和排版对比](output/codex/圆屏字体对比.png)

| 手势 | 操作 |
| --- | --- |
| 轻点桌宠 | 播放跳跃动画 |
| 长按桌宠 | 红色声波出现后说话，松开发送，滑出范围取消 |
| 上滑或下滑 | 查看下一个或上一个项目，原任务继续运行 |
| 双指分开静按约 0.7 秒后松开 | 进入或退出触控板 |
| 触控板中单指滑动、轻点、双指滑动 | 移动光标、左键点击、滚动 |
| 点底部横条 | 返回原主屏，进入设置调节声音、亮度等 |

触控板需要为本机编译的 RoundPad 授予辅助功能权限。用[本地鼠标测试页](output/codex/鼠标测试.html)在空白区域试一下。首次安装和授权细节见[使用说明](docs/USAGE.md)。

## 换个形象，看看天气

示例桌宠叫小补丁。准备自己的 **1536 × 1872 透明 PNG 图集**，按 8 列 × 9 行排好动作。用[换装工具](tools/custom-pet)将其中 41 帧写进新版固件，再刷入圆屏。本版工具只接受本项目发布的原版 v0.9.4 完整 BIN。[查看图集布局和命令](docs/USAGE.md)

![晴、多云、雨、雪和大风的背景变化](docs/weather.gif)

天气跟随 Mac「天气」位置列表的第一项。助手只把场景编号发给圆屏，默认约五分钟刷新。保持位置列表可见并选中第一项有助于读取当前风速。读取不到时回到黑底。触控板模式会隐藏天气动画。

天气读取需要启动助手的应用具有辅助功能权限。要关闭天气，可使用 `ROUNDOS_WEATHER=0 zsh "启动 Codex 圆屏.command"`。

## 开发与验证

[ESP-IDF 固件](firmware/roundos) · [Mac 助手](buddy) · [界面和天气动画](design/buddy) · [测试](tests) · [构建说明](docs/BUILD.md)

已在 1.75C 上验证应用写入、蓝牙任务与额度同步、五种天气模式回读及 Mac 默认天气联动。实机回读确认了天、小时、分钟切换及无重置时间的显示。公开版源码已重新编译，桌面测试包含语音编解码、手势、天气与异常数据。预览图和视频使用示例数据。换装固件已验证镜像校验和与摘要，未逐个刷机验证用户图集。全新空板安装、实际收音和提示音听感仍需在使用环境中核对。

社区项目，第三方组件声明见 [licenses](licenses)。设计思路参考 [Claude Desktop Buddy](https://github.com/vthinkxie/claude-desktop-buddy-esp32)、[Muse Gadget SDK](https://github.com/facebookincubator/muse-gadget-sdk) 与 [Codex Island](https://github.com/WildBeast114514/codex-island-waveshare)。
