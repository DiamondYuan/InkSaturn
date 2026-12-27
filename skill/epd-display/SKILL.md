---
name: epd-display
description: 在 macOS、Windows 或 Linux 上为带四位短 ID 和开机密码的 EPD213 墨水屏注册定时 board 看板。适用于用户要求每隔 N 分钟运行本地 Python 脚本并自动更新屏幕的场景。
---

## 注册定时看板

只注册定时看板。支持带四位短 ID 和开机密码的 0x24 至 0x36 固件。以下命令从仓库根目录执行。

1. 先识别操作系统，按[安装指南](../../docs/setup.md)准备 Python 3.11+ 和本机蓝牙。macOS 使用 LaunchAgent。Windows 用任务计划程序，Linux 用 systemd 用户定时器。三个系统都用本机 Python。缺少环境时明确报告。
2. 询问四位 ID、内容和刷新间隔，说明数据来源。预览用内置示例或静态 JSON，不直接运行未审核脚本。向用户说明脚本以当前账户权限运行，只注册可信脚本。字体随项目提供，不需要安装系统字体。
3. 替换下列 ID、脚本和间隔。在本机交互终端让用户亲自核对脚本、目录和周期，输入 ID 确认并隐藏输入 12 位密码。禁止将密码发到聊天、命令参数、脚本或日志中。不能交互时只给出命令。
4. 首次认证后立即刷新。收到设备确认且后台任务启用才算成功。重名、密码错误或固件不兼容时停止，不尝试其他设备或凭据。

**macOS 和 Linux**

```sh
.venv/bin/python -I skill/epd-display/scripts/register.py 4F2A skill/epd-display/examples/clock.py --minutes 5
```

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -I skill/epd-display/scripts/register.py 4F2A skill/epd-display/examples/clock.py --minutes 5
```

脚本变更会暂停任务。密码明文保存在本机 job.json，日志位于 `local/jobs/<设备标识>/history.md`。详见[任务说明](../../docs/setup.md#管理定时任务)。

## board 脚本

每次运行时向标准输出写一个 UTF-8 JSON 对象，禁止混入日志。仅支持 250×122 黑白看板。每种看板都需要 type。默认省略 title，让内容占满屏幕。需要标题栏时提供 title，可加短标签 badge。保留原有字段时可设 `"header": false` 隐藏两者。除柱状图的空刻度外，文字均用非空字符串。脚本只输出数据，字体、布局和图表由客户端生成。

- list 使用 title 和 items，包含 1 到 4 行文字。
- weather 内置晴、多云、阴、雨、雷雨、雪、雾、大风、晴夜九种图标。最小输入为 `{"type":"weather","condition":"阴天","temperature":16}`。可选 location、time、humidity 和成对的 low、high。使用摄氏度，独占整屏。详见[天气示例和别名](../../docs/weather/README.md)。外部 Bot 可用 board_file.py 更新，预览用 `--weather`。
- budget 和 metric 支持在右上角显示小天气图标和温度。可追加 `"weather":{"condition":"多云","temperature":21}`，天气缺失时省略此字段。见[完整示例](../../docs/tokens/01.json)。
- budget 将已用和剩余并列显示。label、value、remaining、caption 均为字符串，percent 表示已用百分比，values 和可选 labels 格式同 bars。脚本负责计算合计和余量。
- metric 用于单个百分比、时间或金额。value 是大号文字，caption 是说明，percent 为 0 到 100 的数值。显示百分比时 value 也要带上 %。
- progress 逐行比较 1–4 项。items 每项含 label 和数值 percent，未知写 null，0 表示确实用完。
- table 的 columns 是 2–4 列表头，rows 是 1–4 行字符串数组，去掉标题栏可以放 5 行。每行与表头等长，第一列放名称，其余列放格式化数值。
- bars 显示合计 value 和按时间升序排列的 values。用 24、7 或当月天数个非负数字表示各小时、各天的用量或营业额。支持 1–31 个点，未来时段用 null。labels 与 values 等长，保留约 6 个短刻度，其余写空字符串。
- quotas 逐行显示 3–4 个订阅的双周期百分比。columns 是三个列名，items 中每个对象用 label 和 values 表示名称及两个百分比，未知值用 null。
- tiles 展示四个指标。items 恰好四项，每项有 label、字符串 value 和 2–48 个非负数 values。每条趋势线独立缩放，按时间从早到晚排列。
- agenda 适合日程、倒计时或到站信息。左栏自上而下用 label、value、caption 三个字符串。右栏 items 有 3–4 个对象，label 放时间或短名称，value 放事件。
- bars 和 report 还可用 caption 在主数字下补充单位或统计口径。bars 可通过 unit 指定峰值的短单位。
- report 同屏展示 value、趋势柱图 values 和 2–3 行 items。每行含 label 和字符串 value。可选 labels，规则同 bars。适合总营业额、订单量和客单价。

从仓库根目录运行 `.venv/bin/python preview_boards.py`，在 `local/boards/` 查看九种示例的 JSON、原尺寸 PNG 和总览图。加 `--compact` 生成另外九张无标题栏样例到 `local/compact/`。此命令不连接设备。Windows 将解释器换为 `.\.venv\Scripts\python.exe`。

脚本直接在项目虚拟环境中执行，工作目录为脚本所在目录。可以联网、读写文件及导入已安装的依赖。可用 `--read-dir` 设置全局变量 `DATA_DIR`，未指定时为 None。此参数不限制文件访问。脚本最多 64 KiB，输出小于 64 KiB，运行不超过 20 秒。

## 示例

- [Token 九宫格与九份 JSON](../../docs/tokens/README.md) 支持通过 [board_file.py](examples/board_file.py) 定时读取指定目录的 board.json。外部 Bot 只更新文件，客户端完成渲染和蓝牙发送。

- [时间进度](examples/clock.py) 每轮读取本地时间，无外部数据依赖。
- [待办列表](examples/tasks.py) 展示 list 的最小结构。
- [今日用量](examples/tokens.py) 配合 `--read-dir "$HOME/.codex/sessions"` 汇总当日本地会话日志。该权限包括会话正文，先向用户说明范围，仅在明确同意后使用。
- [组合额度](examples/limits.py) 读取指定目录里的 [limits.json 示例](examples/data/limits.json)。每项是五小时和每周剩余百分比，未知写 null。示例数据为模拟值，实际数值由外部 Bot 更新。不要把登录凭据放进这个目录。
- [多项进度](examples/subscriptions.py) 与组合额度共用 limits.json，仅比较每周剩余额度。
- [柱状图](examples/bars.py) 从 [series.json](examples/data/series.json) 读取时序、单位和刻度，计算已知时段合计。换成七天或整月的数据即可显示周报或月报。
- [经营简报](examples/report.py) 从 [sales.json](examples/data/sales.json) 读取每日营业额及累计订单数。以上三个脚本均需指定 `--read-dir`，目录只放允许读取的数据文件。

- [双周期进度](examples/quotas.py) 复用 limits.json，显示三至四个订阅和每个订阅的两条进度。
