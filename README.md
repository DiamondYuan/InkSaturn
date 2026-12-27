# InkOrbit · 让 AI 的看板留在桌面上

一个 macOS 上的墨水屏 Skill。你的脚本输出 JSON，客户端负责排版、定时运行、蓝牙认证和刷新。支持 250×122 黑白显示、天气图标、进度条、表格和柱状图。

![九种紧凑看板，使用模拟数据](docs/compact.png)

## 运行条件

- macOS、Python 3.11+、蓝牙权限。测试环境为 Apple Silicon 和 Python 3.12。
- 使用 EPD213 定制协议的设备，版本 0x24 至 0x31，启动画面显示四位 ID 和 12 位密码。原厂 v1.8 不兼容。仓库只包含客户端，不提供固件或刷机工具。
- 保留完整仓库和虚拟环境。定时任务会引用本机绝对路径。AI 客户端加载 [SKILL.md](skill/epd-display/SKILL.md) 后，从仓库根目录执行命令。

## 先看效果

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python preview_boards.py --tokens
.venv/bin/python preview_boards.py --weather
```

预览输出到 local/，不连接蓝牙。查看 [Token 看板](docs/tokens/README.md)、[天气看板](docs/weather/README.md) 和 [全部字段](skill/epd-display/SKILL.md)。

## 注册第一块屏

将 AB12 换成屏幕 ID。在本机终端审核脚本、确认设备并输入开机密码。注册成功会立即覆盖屏幕，随后每五分钟检查一次。

```sh
.venv/bin/python -I skill/epd-display/scripts/register.py AB12 skill/epd-display/examples/clock.py --minutes 5
```

也可以让外部 Bot 更新专用目录中的 board.json。使用 [board_file.py](skill/epd-display/examples/board_file.py) 和 `--read-dir` 读取。以下是一个示例。

```json
{"type":"metric","value":"501K","percent":50.1,"caption":"今日 Token · 目标 1M","weather":{"condition":"晴","temperature":21}}
```

## 安全和维护

开机密码以明文保存在权限为 600 的本机任务文件。设备重启后需更新密码。脚本在受限环境中执行，仍需人工审核。不要向不可信脚本开放私有文件目录。请阅读[定时任务说明](jobs.md)，了解暂停、移除、重新认证及沙箱限制。

运行测试用 `.venv/bin/python -m unittest discover -s tests`。

## 许可

项目源自 [EPD-nRF5](https://github.com/tsl0922/EPD-nRF5) 的 EPD213 客户端开发，沿用 [GPL v3](LICENSE)。
