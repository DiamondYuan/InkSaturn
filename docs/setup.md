# 在电脑上安装和测试 InkSaturn

用装有 Python 3.11 或更新版本的电脑，打开蓝牙。需要开机显示四位 ID 和 12 位密码的 EPD213 定制固件（0x24 至 0x37）。原厂 v1.8 不兼容。下列命令都从仓库根目录执行。保留项目目录和虚拟环境，后台任务会用到它们。

三个系统都使用项目虚拟环境里的 Python，脚本可以联网、读写文件和启动其他程序。请只注册可信脚本。macOS 使用 LaunchAgent，Windows 使用任务计划程序，Linux 使用 systemd 用户定时器。

## 先预览

预览内置示例不需要蓝牙。字体来自[项目自带的开源字体](../fonts/README.md)。执行完打开 `local/compact/gallery.png` 查看效果。

**macOS 和 Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python preview_boards.py --compact
```

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe preview_boards.py --compact
```

## 准备后台运行

Windows 请在本机 PowerShell 中操作，使用本地 NTFS 目录。Linux 需要 BlueZ，确认普通用户可访问蓝牙且 `systemctl --user list-timers` 可用。保持登录，电脑休眠时可能错过刷新。

## 让桌面时钟上屏

把 4F2A 换成自己屏幕上的 ID。核对脚本、目录与周期，在本机输入 ID 和密码。首次画面会覆盖开机页，此后每 5 分钟检查一次。

**macOS 和 Linux**

```sh
.venv/bin/python -I skill/epd-display/scripts/register.py 4F2A skill/epd-display/examples/clock.py --minutes 5
```

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -I skill/epd-display/scripts/register.py 4F2A skill/epd-display/examples/clock.py --minutes 5
```

## 换成自己的数据

可以让 AI 参考[天气](weather/README.md)、[用量](tokens/README.md)和[看板字段](../skill/epd-display/SKILL.md)。脚本可以直接调用 API，也可让外部程序更新专用目录的 board.json。注册 [board_file.py](../skill/epd-display/examples/board_file.py) 时加 `--read-dir` 并指定该目录的绝对路径。脚本用 DATA_DIR 获取路径。

## 管理定时任务

每台设备只允许一个任务。扫描时需要唯一匹配的广播名。首次认证和刷新成功后，客户端将配置、审核摘要、画面缓存和日志保存到 `local/jobs/<设备标识>/`。Mac 使用 UUID，Windows 和 Linux 使用连字符分隔的蓝牙地址。查看 `history.md` 了解最近一次刷新结果。

**只注册可信脚本。** 密码明文保存在 job.json 中。macOS 和 Linux 文件权限为 600，Windows 目录使用当前用户 ACL。脚本以当前用户权限运行，能联网、读写文件及启动程序。`--read-dir` 只设置 DATA_DIR，不限制访问。脚本工作目录是脚本所在目录，超时为 20 秒。审核摘要覆盖主脚本和任务配置，不覆盖导入模块。

将下面命令里的 DEVICE 换成任务目录名。Windows 使用 `.\.venv\Scripts\python.exe`。

```sh
.venv/bin/python -I jobs.py status DEVICE
```

| 将 status 替换为 | 用途 |
|---|---|
| pause / resume | 暂停或恢复 |
| reauth | 设备重启或密码错误后，重新输入开机密码 |
| remove | 移除任务和凭据，保留日志。更换脚本、目录或周期前先移除再注册 |

当轮重试耗尽后等待下次调度。密码错误或主脚本变化会暂停任务。旧版受限执行任务需要重新注册。未启用屏保且最近一小时确认过的任务会先比较画面，像素相同时跳过蓝牙连接，到期后重新核验。因此设备重启或其他客户端换图可能延迟发现。

macOS 注册扫描和每轮刷新建立连接时，未扫描到设备或超时会额外重试最多 3 次。注册扫描的原因和次数显示在终端，刷新时写入任务的 `history.md`。密码错误、固件不兼容或已进入画面传输阶段均不会触发连接重试。

## macOS 超时屏保

需要 0x37 固件和已注册任务。把 UUID 换成 `local/jobs/` 下的设备目录名。以下两条命令分别用于设置和关闭屏保。

```sh
.venv/bin/python jobs.py saver UUID --image ~/Pictures/rest.png --minutes 30
.venv/bin/python jobs.py saver UUID --off
```

设备保存一张图片。支持静态 PNG、JPEG、WebP，最大 10 MiB、1600 万像素。客户端等比缩放、补白并转换为 250 × 122 黑白红三色。超时须大于任务刷新间隔，建议留出连接重试时间。

启用后，画面不变也会按任务间隔连接设备续时。锁屏时定时任务停止发送，不会向设备发送锁屏通知。以最后一次成功刷新或续时为起点，超过设定时长后设备独立切图，计时精度约 10 秒，连接中会等到断开。解锁后下一次成功刷新恢复看板。暂停或移除任务不会擦除设备上的图片，需要清除时请先执行 `--off`。
