# 跨平台定时看板

适配带四位 ID 的 0x24–0x34 定制固件。请先完成[安装和预览](docs/setup.md)。macOS 用 LaunchAgent，Windows 用当前用户的任务计划程序，Linux 用 systemd 用户定时器。保持登录和蓝牙开启。

以下命令从仓库根目录执行。Windows PowerShell 请将 `.venv/bin/python` 换成 `.\.venv\Scripts\python.exe`。

## 注册

从仓库根目录执行。把 AB12 换成屏幕上的四位 ID。下例每五分钟刷新时间，无须另外启动 Bot。

```sh
.venv/bin/python -I skill/epd-display/scripts/register.py AB12 skill/epd-display/examples/clock.py --minutes 5
```

如果脚本需要数据，可加 `--read-dir /绝对路径/数据目录`。脚本通过 DATA_DIR 读取，目录可不指定。输入格式和示例见 [Skill](skill/epd-display/SKILL.md)。

客户端扫描 30 秒，要求广播名 NRF_EPD_ 加短 ID 唯一匹配。用户审核完整脚本、目录和周期，输入 ID 确认，再隐藏输入开机密码。连接本机 UUID 后核对固件和硬件，密码通过后才执行首次渲染。首帧覆盖密码画面。每台设备只允许一个任务，重复注册不会覆盖。

## 后台运行

首次成功后在 local/jobs/<设备标识>/ 保存 job.json、approval、last.frame 及 history.md。密码明文写入本机配置文件（macOS 和 Linux 权限 600，Windows 目录使用当前用户 ACL）。连接错误留待下次执行。认证拒绝或脚本摘要变化时暂停，渲染错误保留原画面。最近一小时确认过的活动任务先在本机比较像素，相同就跳过蓝牙连接，到期后的下一轮重新核验。期间设备重启或其他客户端覆盖画面可能延迟发现。

## 安全边界

- 启动项固定执行 jobs.py，参数包含设备标识和已审核配置摘要。脚本路径、内容摘要、目录、设备及周期不匹配时拒绝执行。执行的源代码就是已核对的字节。旧版缺少授权记录的任务需要重新注册。
- 三个平台都用项目的 Python 解释器执行[脚本](board_worker.py)，工作目录是脚本所在目录。脚本拥有当前用户权限，可以联网、读写文件、启动进程，也能读取本机任务配置。只注册可信脚本和依赖。摘要仅检查主脚本及任务设置，不覆盖导入的模块。
- `--read-dir` 只设置 DATA_DIR，无法限制访问范围。脚本执行超时为 20 秒。后台环境变量可能与终端不同。
- 从之前的受限执行方式升级时，旧任务需要移除后重新注册，以确认新的运行权限。
- 注册和重新授权须在可信本机终端操作。AI 不应代替用户审核。不要执行来源不明的脚本来做预览。

## 维护

以下命令仅供本机维护。请把 `"$UUID"` 替换为实际任务目录名中的设备标识（Mac 使用 UUID，Windows 和 Linux 使用连字符分隔的蓝牙地址）。重启换密码后用 reauth。要换脚本、周期或目录，先 remove 再重新注册。移除保留历史日志。

```sh
.venv/bin/python -I jobs.py status "$UUID"
.venv/bin/python -I jobs.py pause "$UUID"
.venv/bin/python -I jobs.py resume "$UUID"
.venv/bin/python -I jobs.py reauth "$UUID"
.venv/bin/python -I jobs.py remove "$UUID"
```
