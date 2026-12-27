# 在电脑上安装和测试 InkOrbit

用装有 Python 3.11 或更新版本的电脑，打开蓝牙。需要开机显示四位 ID 和 12 位密码的 EPD213 定制固件（0x24 至 0x36）。原厂 v1.8 不兼容。下列命令都从仓库根目录执行。保留项目目录和虚拟环境，后台任务会用到它们。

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

可以让 AI 参考[天气](../docs/weather/README.md)、[用量](../docs/tokens/README.md)和[看板字段](../skill/epd-display/SKILL.md)。脚本可以直接调用 API，也可让外部程序更新专用目录的 board.json。注册 [board_file.py](../skill/epd-display/examples/board_file.py) 时加 `--read-dir` 并指定该目录的绝对路径。脚本用 DATA_DIR 获取路径。

每块屏幕同时只运行一个任务。密码明文保存在本机，设备重启后需更新。如何更换脚本、更新密码或暂停任务见[定时任务说明](../jobs.md)。
