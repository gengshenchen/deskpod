# DeskPod — 模块化桌面 AI 控制台与便携环境终端

基于 **ESP32-S3 + KiCad 10 + 嘉立创打板/SMT + 三维猴 3D 打印外壳** 的软硬一体开源硬件平台。

- **桌面模式（插 USB-C）**：原生 USB HID 旋钮宏键盘 + 串口推流状态屏 + 255mA (0.51C) 独立电源路径充电。
- **便携模式（拔线锂电）**：内置 `502540` 3.7V 500mAh 锂电 + Wi-Fi/BLE 5.0 + `SHT40` 温湿度监测 + 可控 `3V3_EXT` 休眠断电。
- **扩展生态（背部标准总线）**：双 Qwiic I2C 接口 + 标准 **16-Pin 背面扩展背夹槽**（I2S 音频 / SPI / UART / I2C / 双电源轨 + 44mm 孔距 M2.5 铜螺母固定）。

## 工程文档与交付物索引

- 规范红线：[AGENTS.md](./AGENTS.md)
- 产品需求与电源树：[spec/prd.md](./spec/prd.md)
- 软硬件唯一引脚契约：[spec/pins.yaml](./spec/pins.yaml) → 自动生成 [firmware/include/deskpod_pins.h](./firmware/include/deskpod_pins.h)
- 实时核验 LCSC 料号清单：[spec/bom-plan.md](./spec/bom-plan.md)
- 嘉立创 v0.1 生产下单包（Gerber + BOM + CPL + 三维猴 STEP/STL）：[releases/v0.1/ORDER_AND_DFM_CHECKLIST.md](./releases/v0.1/ORDER_AND_DFM_CHECKLIST.md)
- 参数化 30° 三件套外壳脚本：[mechanics/enclosure.py](./mechanics/enclosure.py)
- ESP32-S3 固件工程与单元测试：[firmware/](./firmware/)
- 上电 Bring-up 防冒烟实操指南：[docs/bringup-guide.md](./docs/bringup-guide.md)
- 硬件学习笔记：[docs/lesson-01-power-and-architecture.md](./docs/lesson-01-power-and-architecture.md)

## 常用工作流命令

```bash
make sync-pins                   # 校验 spec/pins.yaml 并同步生成固件引脚头文件
make fetch-part LCSC=C2913202    # 通过官方国内 lceda.cn 接口拉取符号/封装/3D模型
make check                       # 运行 kicad-cli ERC + DRC 0-Error 门禁
make step                        # 导出整板 3D STEP 模型供 build123d 外壳装配
make render                      # 导出顶/底层 SVG 预览图用于人工与 AI 审图
make release                     # 一键导出嘉立创 v0.1 Gerber / BOM / CPL 生产包
make diy-kit                     # 生成交互式手焊导航图 (iBOM) 与立创散料采购表
make enclosure                   # 运行 build123d 生成三件套 30° 外壳并校验 0 干涉
make fw-test                     # 在 Linux 原生运行 C++ 硬件自检固件核心测试
make rs-test && make rs-esp-build # 运行 Rust 正式固件测试并交叉编译 ESP32-S3 镜像
make fw-hwtest-flash && make fw-monitor # 首板上电：原生 USB-C 烧录 11 步硬件自检并监控串口
make rs-esp-flash                       # 硬件体检通过后：烧录 V1.0 Rust 正式版固件
```
