# InkOrbit v3.6 固件开发

如果开机已显示星球、四位 ID 和三行密码，直接按[看板指南](setup.md)操作即可。更换看板无需刷机。

## 适用范围

固件针对 2.13 英寸、250 × 122 像素的特定蓝牙价签。构建目标为 nRF52811、S112，板卡引脚与控制器需逐项核实。仅凭尺寸、广播名或固件版本不能确认兼容。请先读[硬件及引导程序调研](../research/findings.md)。

| 功能 | 源码 |
|---|---|
| 启动画面、随机密码、图片与 DFU 授权 | [EPD_service.c](../firmware/EPD/EPD_service.c) |
| 蓝牙广播、连接、看门狗与休眠 | [main.c](../firmware/main.c) |
| 供电、SPI、刷新等待 | [EPD_driver.c](../firmware/EPD/EPD_driver.c) |
| 屏幕初始化与黑白差分波形 | [SSD16xx.c](../firmware/EPD/SSD16xx.c) |
| 字形、星球和 DFU 入口授权检查生成 | [provision.py](../firmware/provision.py) |
| Flash 和 RAM 布局 | [链接脚本](../firmware/gcc_nrf52.ld) |

## 在 Mac 上预览

在 InkOrbit 根目录运行。需要 Python 3.11+ 和 Apple 命令行开发工具。预览只用虚构口令，无需 SDK 和设备。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r firmware/requirements.txt
.venv/bin/python firmware/preview_boot.py local/preview
.venv/bin/python -m unittest discover -s tests
```

查看 `local/preview/current.png`。认证测试在临时目录使用模拟凭据和主机程序，不会生成设备调试固件。

## 构建正式版

使用 Arm GNU Toolchain 13.3.Rel1 的 arm-none-eabi 版本和 make。将工具链 bin 加入 PATH 或设置环境变量 ARM_BIN 为该目录的绝对路径。

首次准备依赖时需要[上游仓库](https://github.com/tsl0922/EPD-nRF5/tree/06e5711cab290df9d880582433e6cd35b6e5f48f)的 Git 历史。已有本地仓库可以跳过第一行并替换第二行的路径。准备脚本从固定提交导出 SDK 和 GUI 头文件，排除上游签名工具、独立引导程序工程和 HEX 镜像。依赖留在被 Git 忽略的 firmware/vendor 目录，后续编译可离线完成。第三方组件保留各自许可。

```sh
git clone --no-checkout https://github.com/tsl0922/EPD-nRF5.git ../EPD-nRF5-deps
./firmware/prepare.sh ../EPD-nRF5-deps
./build.sh release
```

构建入口只提供正式版。默认仅接受当次随机开机密码。生成的 `firmware/_build-release/nrf52811_xxaa.bin` 和对应 HEX 均只含应用。[验证脚本](../verify.py)检查生成头文件、镜像一致性、启动向量和地址范围。链接范围从 0x19000 到 0x26000（不含），上限 53,248 字节。本次 Mac 构建占 33,216 字节。工具链可能报告 newlib 文件操作桩警告，应用没有使用文件系统。

## 在设备上使用前

先核对芯片、引脚、屏幕控制器、分区、SoftDevice 和 Bootloader，并确认有恢复方案。应用镜像不能当作完整烧录包或无线升级包。此构建流程不签名、不连接设备、不刷机。应用内进入 DFU 需单独认证，进入后由已有引导程序决定是否接受升级包。不要把上游公开示例密钥当作专属凭据。

[协议与命令](../research/protocol.md) · [波形与刷新](../research/refresh.md) · [功耗模型](../research/power.md) · [代码来源](../research/firmware-origin.md) · [资料链接](../research/references.md)

## 续航估算

按[松下 CR2450 标称容量](https://energy.panasonic.com/dam/master/pdf/en/datasheet/lithium/CR2450_Datasheet_EN.pdf)每颗 620 mAh、两颗并联、可用比例 80% 计算，预算为 992 mAh。假设待机平均电流 15–35 µA，每次黑白快刷额外消耗 12–25 mA·s。沿用早期版本的预算参数，未确认具体设备电池配置或实测 v3.4 平均电流。

每天消耗的 mAh = 待机 µA × 0.024 + 每日刷新次数 × 单次额外 mA·s ÷ 3600。用可用容量除以每天消耗即可得到估算天数。供电电压无法直接换算成剩余天数。
