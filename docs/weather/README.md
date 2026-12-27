# 天气看板

![250×122 单色天气看板，九组模拟数据](gallery.png)

外部脚本提供天气和摄氏温度，客户端选择图标并生成整张黑白图片。屏幕沿用已有的图片协议，无需安装图标或升级固件。

## 最小输入

```json
{"type":"weather","condition":"雨天","temperature":12}
```

## 完整输入

```json
{
  "type": "weather",
  "condition": "晴",
  "temperature": 26,
  "location": "杭州",
  "low": 18,
  "high": 28,
  "humidity": 46,
  "time": "10:30"
}
```

- `temperature`、`low`、`high` 使用 -99 到 99 的摄氏度数值，最多显示一位小数。最低温和最高温一起提供。
- `location` 建议用简短地名。`humidity` 为 0 到 100 的整数。`time` 是天气数据的当地观测时间，使用 24 小时制 HH:MM。
- 省略缺失的可选字段。天气占满整屏，不绘制通用标题栏。气象数据由外部提供，看板不主动定位、联网或推断昼夜。

| 图标 | condition 输入示例 |
| --- | --- |
| 晴 | 晴天、sunny、clear |
| 多云 | 少云、cloudy、partly_cloudy |
| 阴 | 阴天、overcast |
| 雨 | 雨天、小雨、阵雨、rain |
| 雷雨 | 雷阵雨、thunderstorm |
| 雪 | 小雪、大雪、snow |
| 雾 | 大雾、fog |
| 大风 | 有风、windy |
| 晴夜 | 夜晴、clear_night |

同一类天气共用图标和名称，例如小雨与大雨均显示为雨。未知天气会触发校验错误，定时任务保留原画面。

## 定时刷新

直接让已注册的脚本打印一份 JSON，或让外部 Bot 更新指定目录下的 `board.json`，使用 [board_file.py](../../skill/epd-display/examples/board_file.py) 定时读取。文件里只放一个对象。可从 [九份示例](examples.json) 中任选一项。不要把天气服务密钥放入该目录。

若要新注册，先在专用目录 `$HOME/epd-weather` 中准备好 `board.json`，从仓库根目录运行以下命令，将 AB12 替换成实际设备 ID，按终端提示确认并输入密码。首次刷新会覆盖当前画面。

```sh
.venv/bin/python -I skill/epd-display/scripts/register.py AB12 \
  skill/epd-display/examples/board_file.py --minutes 15 \
  --read-dir "$HOME/epd-weather"
```

## 离线预览

在仓库根目录执行 `.venv/bin/python preview_boards.py --weather`。九份单独的 JSON、原尺寸 PNG 和拼图会写到 `local/weather/`。预览使用模拟数据，不连接设备。
