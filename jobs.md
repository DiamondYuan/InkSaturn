# macOS 定时 board

面向 0x24–0x31 的短 ID 固件。使用仓库中的 .venv 和 boards.py。客户端用用户级 LaunchAgent 定时执行 Python 脚本，登录后生效，电脑休眠期间无法保证准时。

## 注册

从仓库根目录执行。把 AB12 换成屏幕上的四位 ID。下例每五分钟刷新时间，无须另外启动 Bot。

```sh
.venv/bin/python -I skill/epd-display/scripts/register.py AB12 skill/epd-display/examples/clock.py --minutes 5
```

如果脚本需要数据，可加 `--read-dir /绝对路径/数据目录`。脚本通过 DATA_DIR 读取，目录可不指定。输入格式和示例见 [Skill](skill/epd-display/SKILL.md)。

客户端扫描 30 秒，要求广播名 NRF_EPD_ 加短 ID 唯一匹配。用户审核完整脚本、目录和周期，输入 ID 确认，再隐藏输入开机密码。连接本机 UUID 后核对固件和硬件，密码通过后才执行首次渲染。首帧覆盖密码画面。每台设备只允许一个任务，重复注册不会覆盖。

## 后台运行

首次成功后在 local/jobs/<UUID>/ 保存 job.json、approval、last.frame 及 history.md。密码明文写入 600 权限的配置文件。连接错误留待下次执行。认证拒绝或脚本摘要变化时暂停，渲染错误保留原画面。最近一小时确认过的活动任务先在沙箱中比较像素，相同就跳过蓝牙连接，到期后的下一轮重新核验。期间设备重启或其他客户端覆盖画面可能延迟发现。

## 安全边界

- 启动项固定执行 jobs.py，参数包含 UUID 和已审核配置摘要。脚本路径、内容摘要、目录、设备及周期不匹配时拒绝执行。执行的源代码就是已核对的字节。旧版缺少授权记录的任务需要重新注册。
- [执行器](board_worker.py) 使用隔离模式、空环境和 macOS sandbox_init。沙箱初始化失败时拒绝运行。默认拒绝网络、文件写入和创建其他进程，只读系统运行库及显式授权的数据目录。脚本不接收密码。目录中的所有文件和未来更新都可能被脚本读取并显示，请使用专用数据目录。
- 用户级任务及摘要无法抵御能改写客户端、授权记录或 LaunchAgent 的同一账户程序。不要让不可信工具取得这类权限。文件权限 600 无法隔离同一账户。此沙箱依赖 macOS 的旧接口，系统升级后需复测。
- 注册和重新授权须在可信本机终端操作。AI 不应代替用户审核。不要执行来源不明的脚本来做预览。

## 维护

以下命令仅供本机维护，使用任务目录名中的 UUID。重启换密码后用 reauth。要换脚本、周期或目录，先 remove 再重新注册。移除保留历史日志。

```sh
.venv/bin/python -I jobs.py status "$UUID"
.venv/bin/python -I jobs.py pause "$UUID"
.venv/bin/python -I jobs.py resume "$UUID"
.venv/bin/python -I jobs.py reauth "$UUID"
.venv/bin/python -I jobs.py remove "$UUID"
```
