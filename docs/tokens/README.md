# Token 看板示例

![九种无标题栏 Token 看板，示例数据](gallery.png)

每张图都是 250×122 的单色输出，放大三倍展示。点击下表的编号可直接查看完整 JSON。所有数字均为模拟值，K 和 M 分别代表千和百万。

| JSON | 用途 | 字段约定 |
| --- | --- | --- |
| [01](01.json) | 今日用量与余量 | `budget` 把 501K 已用量和 499K 余量放在一起。柱高单位为千 Token，24 个点从零点排起 |
| [02](02.json) | 订阅剩余额度 | `quotas` 每行两个独立的剩余百分比。数据缺失填 `null`，真实为零填 `0` |
| [03](03.json) | 当前会话上下文 | `metric` 显示本次窗口已占容量，和账户订阅额度分开统计 |
| [04](04.json) | 按模型统计 | `table` 输入加输出等于总量，最后一行为合计 |
| [05](05.json) | 输入、输出和缓存 | `tiles` 四条线各自缩放，均展示近七天。示例的输入已含缓存读取，不重复相加 |
| [06](06.json) | 距额度重置 | `agenda` 由数据源在每次更新时算出倒计时，图片本身不会走时 |
| [07](07.json) | 近七天用量 | `report` 按天绘图，右栏给出日均、峰值和今天的用量 |
| [08](08.json) | 月度费用 | `budget` 按美元展示每日费用与自设预算。替换成账单数据即可，不内置任何模型定价 |
| [09](09.json) | 项目占比 | `progress` 并排比较四个项目，百分比按总量四舍五入 |

## 在右上角显示天气

[今日用量](01.json) 已包含小天气图标和温度。给 `budget` 或 `metric` 增加可选的 `weather` 对象即可。单指标示例可以直接写入 board.json。

```json
{"type":"metric","value":"501K","percent":50.1,"caption":"今日 Token · 目标 1M","weather":{"condition":"雨天","temperature":12}}
```

温度用摄氏度数值。支持[九类天气和别名](../weather/README.md)。天气由外部脚本提供，无数据时省略整个 weather 字段，恢复原布局。

## JSON 怎么传

定时器每次启动已注册的 Python 脚本。脚本向标准输出写一个 UTF-8 JSON 对象，客户端读取并校验，渲染为黑白像素，再认证并通过蓝牙发送图像。JSON 中不放设备 ID、密码或密钥。标准输出不要混入日志、Markdown 或第二个对象。源文件和输出分别保持在 64 KiB 以内，输出必须小于 65536 字节。

最小示例可以直接保存为 Python 脚本。将 used 和 goal 换成每轮读取的统计量即可。

```python
import json

used, goal = 501_000, 1_000_000
print(json.dumps({
    "type": "metric",
    "value": f"{used:,}",
    "percent": min(100, used * 100 / goal),
    "caption": f"今日 Token · 目标 {goal:,}"
}))
```

## 让外部 Bot 只写 JSON

用 [board_file.py](../../skill/epd-display/examples/board_file.py) 做固定的读取脚本。它从指定目录读取 `board.json`，输出一个看板对象。Bot 只需更新这一个数据文件，下一轮会自动读取。可以直接切换布局。建议在同一目录先写临时文件再原子替换，避免读到半个文件。不要把凭据或会话原文放在指定目录。

以下命令从仓库根目录运行。先复制一份示例，保留已有文件。

```sh
mkdir -p "$HOME/epd-token-demo"
cp -n docs/tokens/01.json "$HOME/epd-token-demo/board.json"
```

如需定时上屏，将 AB12 换成目标短 ID，在本机终端审核并输入密码。首次成功会覆盖当前画面，之后每五分钟检查一次。

```sh
.venv/bin/python -I skill/epd-display/scripts/register.py AB12 \
  skill/epd-display/examples/board_file.py --minutes 5 \
  --read-dir "$HOME/epd-token-demo"
```

只修改 board.json 无须重新注册。读取脚本发生变化会触发重新审核。可信脚本可以直接访问 API，也可让外部 Bot 更新数据文件。未接数据源时示例保持静态。运行机制见[定时任务](../../docs/setup.md#管理定时任务)。

## 离线预览

从仓库根目录运行 `.venv/bin/python preview_boards.py --tokens`，会将九份 JSON 的原尺寸 PNG 和拼图输出到 `local/tokens/`，不会连接设备。更新本文插图时将 `local/tokens/gallery.png` 复制到 `docs/tokens/gallery.png`。
