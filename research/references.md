# 参考资料与复现入口

整理日期 2026-12-27。这里保留来源、用途和关键版本。外部项目未整体复制，实机记录的适用范围见[调研记录](findings.md)。

## 固件与网页

- [EPD-nRF5 上游](https://github.com/tsl0922/EPD-nRF5) · [v1.8 快照](https://github.com/tsl0922/EPD-nRF5/tree/25c5288bd72e565e7b442fbe4e33abc6290c1a6b) · [板卡列表](https://github.com/tsl0922/EPD-nRF5/blob/06e5711cab290df9d880582433e6cd35b6e5f48f/docs/devices.md) · [应用构建与刷机边界](../docs/firmware.md)。
- [PR 12](https://github.com/tsl0922/EPD-nRF5/pull/12) · [2.13 英寸驱动](https://github.com/tsl0922/EPD-nRF5/blob/17d0c74ec92624913d646f1b519db59d14f2f321/EPD/SSD16xx.c) · [引脚](https://github.com/tsl0922/EPD-nRF5/blob/17d0c74ec92624913d646f1b519db59d14f2f321/EPD/EPD_service.c)。
- [PR 20](https://github.com/tsl0922/EPD-nRF5/pull/20) · [GCC 与 Windows EpdHub 源码](https://github.com/tsl0922/EPD-nRF5/tree/26e9be6fbc8d77d9889a94ed0fd2864b81a44ab8)。作者的 OTA 实测是 4.2 英寸。
- [原版网页](https://tsl0922.github.io/EPD-nRF5/) · [2.13 英寸网页](https://epdiy-tag.github.io/) · [发送协议](https://github.com/Epdiy-tag/Epdiy-tag.github.io/blob/main/js/main.js) · [旋转与补白](https://github.com/Epdiy-tag/Epdiy-tag.github.io/blob/main/js/dithering.js)。这些网页适用于旧协议。
- [原仓库演示视频](https://www.bilibili.com/video/BV1KWAVe1EKs) · [盒马 52811 烧录探针夹](https://oshwhub.com/tsl0922/he-ma-52811-shao-lu-tan-zhen)。使用前先核对 PCB。

## 芯片、升级、构建

- [Nordic nRF52811](https://www.nordicsemi.com/products/nrf52811) · [nRF52811 规格书](https://github.com/tsl0922/EPD-nRF5/blob/06e5711cab290df9d880582433e6cd35b6e5f48f/docs/datasheets/nRF52811_PS_v1.2.pdf) · [nRF52810 对照](https://github.com/tsl0922/EPD-nRF5/blob/06e5711cab290df9d880582433e6cd35b6e5f48f/docs/datasheets/nRF52810_PS_v1.5.pdf) · [SSD1619A](https://github.com/tsl0922/EPD-nRF5/blob/06e5711cab290df9d880582433e6cd35b6e5f48f/docs/datasheets/SSD1619A.pdf) · [SSD1683](https://github.com/tsl0922/EPD-nRF5/blob/06e5711cab290df9d880582433e6cd35b6e5f48f/docs/datasheets/SSD1683.pdf)。规格书不能证明实机型号。
- [v1.8 DFU 配置](https://github.com/tsl0922/EPD-nRF5/blob/v1.8/SDK/17.1.0_ddde560/dfu/sdk_config.h) · [命令处理](https://github.com/tsl0922/EPD-nRF5/blob/v1.8/SDK/17.1.0_ddde560/components/libraries/bootloader/dfu/nrf_dfu_req_handler.c) · [上游验签策略变更](https://github.com/tsl0922/EPD-nRF5/commit/1a1b52958572c297bab1ef79ab2fcd3084f096e6)。
- [Arm GCC 13.3.Rel1 Mac ARM64 工具链](https://developer.arm.com/-/media/Files/downloads/gnu/13.3.rel1/binrel/arm-gnu-toolchain-13.3.rel1-darwin-arm64-arm-none-eabi.tar.xz) · [Nordic nrfutil 6.1.7](https://pypi.org/project/nrfutil/6.1.7/) · [Bleak](https://github.com/hbldh/bleak) · [Pillow](https://github.com/python-pillow/Pillow)。

快刷专题见[模块与刷新调研](refresh.md)。
