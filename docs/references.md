# 参考资料与致谢

## 上游源码与许可

InkSaturn 的固件基于 [tsl0922/EPD-nRF5](https://github.com/tsl0922/EPD-nRF5)，沿用 [GPL v3](../LICENSE)。项目保留了上游蓝牙初始化和屏幕驱动代码，增加开机认证、图片传输、差分刷新和升级入口授权。

- [构建基线 06e5711](https://github.com/tsl0922/EPD-nRF5/tree/06e5711cab290df9d880582433e6cd35b6e5f48f) 提供 nRF5 SDK 17.1.0 和 GUI 头文件。[依赖准备脚本](../firmware/prepare.sh) 固定这一版本。SDK 和预编译库适用各自的许可。
- [PR #12](https://github.com/tsl0922/EPD-nRF5/pull/12) 的 [2.13 英寸驱动](https://github.com/tsl0922/EPD-nRF5/blob/17d0c74ec92624913d646f1b519db59d14f2f321/EPD/SSD16xx.c) 和 [引脚配置](https://github.com/tsl0922/EPD-nRF5/blob/17d0c74ec92624913d646f1b519db59d14f2f321/EPD/EPD_service.c) 用于板卡适配。
- [PR #20](https://github.com/tsl0922/EPD-nRF5/pull/20) 的 [26e9be6 版本](https://github.com/tsl0922/EPD-nRF5/tree/26e9be6fbc8d77d9889a94ed0fd2864b81a44ab8) 提供 GCC 构建和应用框架参考。
- [EPDiy Tag 的像素转换](https://github.com/Epdiy-tag/Epdiy-tag.github.io/blob/main/js/dithering.js) 用于核对旋转和补白。旧网页不支持 InkSaturn 的认证协议。
- [Noto Sans SC 和 Roboto Mono](../fonts/README.md) 随附 SIL Open Font License 1.1。

## 屏幕和波形

- [HMCLOCK 的波形表长度探测](https://github.com/tpunix/HMCLOCK/blob/0d1a576da2365b7fc1efa0d9e4174b784282152a/src/epd/epd.c) 和 [GxEPD2 黑白差分表](https://github.com/ZinggJM/GxEPD2/blob/de82887e77a78528ea386e68bba2cb0291d2c319/src/epd/GxEPD2_213_B72.cpp) 提供了探测方法与新旧像素映射参考。项目不同，参数没有直接互换。
- [SSD1619A](https://cursedhardware.github.io/epd-driver-ic/SSD1619A.pdf#page=15)、[SSD1675B](https://cursedhardware.github.io/epd-driver-ic/SSD1675B.pdf#page=14)、[SSD1680](https://cdn-learn.adafruit.com/assets/assets/000/097/631/original/SSD1680_Datasheet.pdf#page=15) 的寄存器布局不同。请根据具体面板核对控制器。

## 芯片、构建和升级

- [Nordic nRF52811](https://www.nordicsemi.com/products/nrf52811) · [nRF52811 规格书](https://github.com/tsl0922/EPD-nRF5/blob/06e5711cab290df9d880582433e6cd35b6e5f48f/docs/datasheets/nRF52811_PS_v1.2.pdf) · [nRF52810 对照](https://github.com/tsl0922/EPD-nRF5/blob/06e5711cab290df9d880582433e6cd35b6e5f48f/docs/datasheets/nRF52810_PS_v1.5.pdf)。
- [v1.8 DFU 配置](https://github.com/tsl0922/EPD-nRF5/blob/v1.8/SDK/17.1.0_ddde560/dfu/sdk_config.h) · [命令处理](https://github.com/tsl0922/EPD-nRF5/blob/v1.8/SDK/17.1.0_ddde560/components/libraries/bootloader/dfu/nrf_dfu_req_handler.c) · [上游验签策略变更](https://github.com/tsl0922/EPD-nRF5/commit/1a1b52958572c297bab1ef79ab2fcd3084f096e6)。
- [Arm GCC 13.3.Rel1 Mac ARM64 工具链](https://developer.arm.com/-/media/Files/downloads/gnu/13.3.rel1/binrel/arm-gnu-toolchain-13.3.rel1-darwin-arm64-arm-none-eabi.tar.xz) · [Nordic nrfutil 6.1.7](https://pypi.org/project/nrfutil/6.1.7/) · [Bleak](https://github.com/hbldh/bleak) · [Pillow](https://github.com/python-pillow/Pillow)。
- [松下 CR2450 规格书](https://energy.panasonic.com/dam/master/pdf/en/datasheet/lithium/CR2450_Datasheet_EN.pdf) 提供续航估算采用的单颗 620 mAh 标称容量。
