# InkSaturn v3.7 固件开发

如果开机已显示星球、四位 ID 和三行密码，直接按[看板指南](setup.md)操作即可。更换看板无需刷机。

## 硬件参数

固件针对 2.13 英寸、250 × 122 像素的特定蓝牙价签。构建目标为 nRF52811、S112，板卡引脚与控制器需逐项核实。仅凭尺寸、广播名或固件版本不能确认兼容。芯片和面板控制器的精确型号仍需结合实物确认。

样机的 GPIO 编号如下，均为十进制。板卡配置的型号字节为 02，唤醒和 LED 字段均为 FF。

| MOSI | SCLK | CS | DC | RST | BUSY | BS | EN |
|---|---|---|---|---|---|---|---|
| 20 | 19 | 6 | 5 | 4 | 3 | 2 | 7 |

横屏画布为 250 × 122，传输时每列补齐到 128 位。像素布局见[蓝牙协议](protocol.md)。

## 源码导航

| 功能 | 源码 |
|---|---|
| 启动画面、随机密码、图片与 DFU 授权 | [EPD_service.c](../firmware/EPD/EPD_service.c) |
| 蓝牙广播、连接、看门狗与休眠 | [main.c](../firmware/main.c) |
| 供电、SPI、刷新等待 | [EPD_driver.c](../firmware/EPD/EPD_driver.c) |
| 屏幕初始化与黑白差分波形 | [SSD16xx.c](../firmware/EPD/SSD16xx.c) |
| 字形、星球和 DFU 入口授权检查生成 | [provision.py](../firmware/provision.py) |
| Flash 和 RAM 布局 | [链接脚本](../firmware/gcc_nrf52.ld) |

## 在 Mac 上预览

在 InkSaturn 根目录运行。需要 Python 3.11+ 和 Apple 命令行开发工具。预览只用虚构口令，无需 SDK 和设备。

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

构建入口只提供正式版。默认仅接受当次随机开机密码。生成的 `firmware/_build-release/nrf52811_xxaa.bin` 和对应 HEX 均只含应用。[验证脚本](../verify.py)检查生成头文件、镜像一致性、启动向量和地址范围。链接范围从 0x19000 到 0x24000（不含），上限 45,056 字节。本次 Mac 构建占 33,924 字节。工具链可能报告 newlib 文件操作桩警告，应用没有使用文件系统。

## 局部刷新

默认使用 20 帧黑白差分波形。样机可回读 153 字节 LUT，局刷提交到回执约 1 秒，不含扫描和连接。屏幕仍通过 SPI 接收整帧，新旧像素的差异决定哪些像素被驱动。

反复切换同一组数字时，连续 30 次局刷会留下明显灰影。为控制残影，v3.7 最多连续局刷 **5 次**，下次画面变化时全刷并重置计数。无变化且未写入数据时跳过刷新。

首次显示、前帧失效、非连续黑白画面、红层写入、黑层变化超过 400 字节、写入乱序或重叠、未探测到匹配的 LUT 时都会提前全刷。详见[设备端判断](../firmware/EPD/EPD_service.c)和[计数测试](../tests/test_refresh_limit.py)。

## 无线升级边界

样机曾接受硬件版本 52、SoftDevice ID `0x0126`、仅含应用的升级包。该结果不代表所有同尺寸设备使用相同引导程序，也不能证明设备强制验签。屏保占用 `[0x24000, 0x26000)` 两页，旧布局的 8 KiB 配置空间仍从 `0x26000` 开始，参考引导程序从 `0x28000` 开始。

先核对芯片、引脚、屏幕控制器、分区、SoftDevice 和 Bootloader，并确认有恢复方案。应用镜像不能当作完整烧录包或无线升级包。此构建流程不签名、不连接设备、不刷机。应用内进入 DFU 需单独认证，进入后由已有引导程序决定是否接受升级包。不要把上游公开示例密钥当作专属凭据。

## 续航估算

空闲时设备约每 2 秒广播一次，写屏后关闭屏幕供电，按需读取 VDD。电压不能直接换算成剩余天数。

README 的快刷估算按两颗 620 mAh 电池并联、80% 可用容量、待机 15–35 µA 和每次快刷 12–25 mA·s 计算。未计定期全刷和重试。实际续航需测量整板待机电流及每种刷新消耗，再按实际次数加权。

[蓝牙协议](protocol.md) · [源码、数据手册与许可](references.md)
