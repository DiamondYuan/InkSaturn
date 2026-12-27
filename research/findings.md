# 设备与固件调研

本文保留早期硬件判断和上游版本差异。A、B 为样机代号。当前正式版的构建方式见[固件指南](../docs/firmware.md)。

## 已测与推测

两块样机最初的应用版本均为 0x18，配置通知均为 25 字节。共同前缀为 `14 13 06 05 04 03 02 02 FF FF 07`，依次是 MOSI、SCLK、CS、DC、RST、BUSY、BS、型号、唤醒、LED、EN。仓库 v1.8 的配置只有 13 字节，无法认定是同一固件。未知扩展配置不做写回。

[PR #12](https://github.com/tsl0922/EPD-nRF5/pull/12) 固定到 17d0c74ec92624913d646f1b519db59d14f2f321。盒马 AESL0213C 的 nRF52811 引脚匹配，驱动编号却是 0x0D。当前按 nRF52811、S112、SSD1619 三色做假设，未用芯片丝印或 FICR 确认。采用 PR 的 128×250 和 2020 屏 X 偏移 8，保留实机编号 02。旧驱动符号仍带 420，专用构建只注册这一块屏。偏移尚未实测。

[PR #20](https://github.com/tsl0922/EPD-nRF5/pull/20) 固定到 26e9be6fbc8d77d9889a94ed0fd2864b81a44ab8。复用 GCC 构建和应用基础，移除日历、时钟、原始寄存器写入、参数擦除和引脚配置命令。保留系统计时喂狗及原有 Buttonless DFU。Windows EpdHub 没有移植。

## v1.8 测试

[网页控制器](https://github.com/Epdiy-tag/Epdiy-tag.github.io/blob/main/js/dithering.js) 和实测一致，250×122 横图逆时针转 90 度，每行补白至 16 字节，4000 字节一层。双层 34 包约 1.1 秒，单层 17 包约 0.56 秒。单层测试无可用视频，未证实红色是否残留。另一轮录像黑白约 8–9 秒清晰，红色约 11–12 秒。v1.8 无已确认的刷新完成通知。

## OTA 兼容性边界

B 曾进入 DfuTarg，约 121 秒自动返回原应用，回读 0x18。这只证明能进出引导模式。未对 A 做该实验。

仓库 v1.8 的 nRF52 引导程序起点为 0x28000，两个 PR 所带版本为 0x29000。按旧布局，应用从 0x19000 开始，扣除 8192 字节配置区后上限 0x26000（不含），共 53248 字节。链接脚本已收紧到该范围。实机布局未知。

v1.8 仓库引导文件在 0x2D474 存有与仓库示例签名材料匹配的公钥。原开发环境曾对应用数据做 ECDSA 签名及验签，未生成或验证 Nordic DFU 初始化包。两个 PR 的预编译引导文件与旧版有差异，未找到相同的原始公钥序列，见[上游变更](https://github.com/tsl0922/EPD-nRF5/commit/1a1b52958572c297bab1ef79ab2fcd3084f096e6)。现机公钥、版本策略、协议栈 ID 和恢复能力都未核实。公开示例密钥不能作为私有信任根，0x23 之前的应用密码也不保护 DFU。请勿用默认打包脚本直接升级。

仓库 S112 7.3.0 HEX 在 MBR 之后的协议栈信息结构中报告 FWID 0x0126，与 v1.8 脚本参数一致。新应用版本字节为 0x21，不能照抄 PR #20 打包脚本的 0x19。Mac GCC 13.3.Rel1 链接时有 newlib 的文件读写和定位桩警告，当前固件不使用文件系统。

## 2026-12-27 B 实机升级补记（取代上文升级前状态）

B 的 DFU 查询 0A、0B00 分别返回 600A02 和 600B02，不支持硬件及版本查询。B 接受了 HW 52、SD 0x126、应用 0x21 的签名初始化包，不能据此证明引导程序强制验签。

## B 0x24 后的 Bootloader 密钥轮换评估（仅离线）

结论为 Nordic 标准方案可行，B 尚不能确认。未连接设备、未生成新密钥或升级包。0x23 起应用对 Buttonless DFU 入口单独授权，0x24 延续这一机制。该授权和引导程序的签名验证相互独立。

- [Nordic Bootloader](https://docs.nordicsemi.com/r/bundle/nrf5_sdk_v17.1.1/page/lib_bootloader.html) 与 [更新验证](https://docs.nordicsemi.com/r/bundle/nrf5_sdk_v17.1.1/page/lib_bootloader_dfu_validation.html) 说明标准流程。仓库 SDK 17.1.0 的 [验签判断](https://github.com/tsl0922/EPD-nRF5/blob/06e5711cab290df9d880582433e6cd35b6e5f48f/SDK/17.1.0_ddde560/components/libraries/bootloader/dfu/nrf_dfu_validation.c#L318) 对 Bootloader 更新强制验签，[版本检查](https://github.com/tsl0922/EPD-nRF5/blob/06e5711cab290df9d880582433e6cd35b6e5f48f/SDK/17.1.0_ddde560/components/libraries/bootloader/dfu/nrf_dfu_ver_validation.c#L257) 要求严格递增，[激活逻辑](https://github.com/tsl0922/EPD-nRF5/blob/06e5711cab290df9d880582433e6cd35b6e5f48f/SDK/17.1.0_ddde560/components/libraries/bootloader/nrf_bootloader_fw_activation.c#L268) 通过 MBR 将新引导程序安装到原位置。新镜像内置自己的公钥，过渡包由当前受信任的旧密钥签名。之后使用新的私钥签发更新，私钥需独立离线备份。
- [仓库打包脚本](https://github.com/tsl0922/EPD-nRF5/blob/06e5711cab290df9d880582433e6cd35b6e5f48f/tools/make-ota-nrf52.bat) 的 OTA 包只包含应用。脚本生成初始 settings 所用版本 1 不代表 B 的真实引导版本。B 之前不支持只读硬件和版本查询。应用版本 0x24、成功接收示例密钥签名的应用都不能确认引导更新权限。仓库示例私钥公开。
- IntelHex 离线读取 tools/bootloader/bl_nrf52811_xxaa_s112.hex，去掉 UICR 段，v1.8 为 [0x28000, 0x2DBFC)，23548 字节。当前 HEAD 为 [0x29000, 0x2D89C)，18588 字节。两者链接地址不同，不能直接互换。假设旧布局、应用从 0x19000 开始、预留 8192 字节，现应用 27968 字节按 4096 对齐占 28672 字节，剩 24576 字节可暂存。旧镜像按页对齐恰占全部暂存空间。实际布局和新镜像大小待核实。
- 操作前要确认 B 的引导程序来源、起始地址、签名策略、版本、MBR 参数页、settings 和 S112 兼容性。先在同款备用板验证更新后能启动、能再次 DFU、能接受新签名并拒绝旧签名，确认 SWD 可恢复及可能的整片擦除影响。若无法证实旧密钥受信任或无硬件恢复方案，保留现状。
