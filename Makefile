SHELL := /usr/bin/env bash
.DEFAULT_GOAL := help

KICAD_DIR := hardware/kicad
LIB_DIR   := hardware/libs
OUT_DIR   := build
SCH_FILE  := $(firstword $(wildcard $(KICAD_DIR)/*.kicad_sch))
PCB_FILE  := $(firstword $(wildcard $(KICAD_DIR)/*.kicad_pcb))

.PHONY: help fetch-part fetch-all-parts sync-pins erc drc check step render release lceda-zip enclosure fw-test fw-build fw-flash fw-hwtest-build fw-hwtest-flash fw-monitor rs-test rs-check rs-sim rs-render rs-esp-build rs-esp-flash clean

help: ## 显示可用硬件 CI 命令
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

fetch-part: ## 从立创商城国内接口拉取真实符号/封装/3D模型 (用法: make fetch-part LCSC=C2913202)
	@test -n "$(LCSC)" || (echo "请指定 LCSC 料号，例如: make fetch-part LCSC=C2913202" && exit 1)
	@mkdir -p $(LIB_DIR)
	~/work/hardware/scripts/lceda2kicad --full --overwrite --project-relative --output $(LIB_DIR)/lcsc.kicad_sym --lcsc_id $(LCSC)
	@sed -i 's|\$${KIPRJMOD}/hardware/libs/|\$${KIPRJMOD}/../libs/|g' $(LIB_DIR)/lcsc.pretty/*.kicad_mod

fetch-all-parts: ## 按 spec/bom-plan.md 批量拉取/还原全部 29 颗立创封装与 3D STEP 模型
	@mkdir -p $(LIB_DIR)
	~/work/hardware/scripts/lceda2kicad --full --overwrite --project-relative --output $(LIB_DIR)/lcsc.kicad_sym --lcsc_id \
		C2913202 C78988 C725790 C408335 C7519 C7461849 C15127 C8678 C165948 C160404 \
		C295747 C2976072 C2286 C72043 C318884 C431540 C255515 C5184526 \
		C23186 C4190 C21190 C23162 C25803 C31850 C25804 C14663 C57112 C15850 C45783 C1653 C8545
	@sed -i 's|\$${KIPRJMOD}/hardware/libs/|\$${KIPRJMOD}/../libs/|g' $(LIB_DIR)/lcsc.pretty/*.kicad_mod

sync-pins: ## 从 spec/pins.yaml 校验并同步生成 firmware/include/deskpod_pins.h
	python3 scripts/gen_pins_header.py

erc: ## 运行 KiCad 原理图电气规则检查 (0 Error 门禁)
	@test -n "$(SCH_FILE)" || (echo "未找到 $(KICAD_DIR)/*.kicad_sch" && exit 1)
	@mkdir -p $(OUT_DIR)
	kicad-cli sch erc --format json --severity-error --exit-code-violations -o $(OUT_DIR)/erc.json "$(SCH_FILE)"
	@echo "[OK] ERC passed: $(OUT_DIR)/erc.json"

drc: ## 运行 KiCad PCB 设计规则检查 (0 Error 门禁)
	@test -n "$(PCB_FILE)" || (echo "未找到 $(KICAD_DIR)/*.kicad_pcb" && exit 1)
	@mkdir -p $(OUT_DIR)
	kicad-cli pcb drc --format json --severity-error --exit-code-violations -o $(OUT_DIR)/drc.json "$(PCB_FILE)"
	@echo "[OK] DRC passed: $(OUT_DIR)/drc.json"

check: erc drc ## 运行全套硬件自动化检查 (ERC + DRC)

step: ## 导出整板 3D STEP 模型用于外壳装配与干涉检查
	@test -n "$(PCB_FILE)" || (echo "未找到 $(KICAD_DIR)/*.kicad_pcb" && exit 1)
	@mkdir -p $(OUT_DIR)
	kicad-cli pcb export step --subst-models -o $(OUT_DIR)/board.step "$(PCB_FILE)"
	@echo "[OK] Exported $(OUT_DIR)/board.step"

render: ## 导出 PCB 顶层/底层 SVG 预览图用于人工与 AI 视觉审查
	@test -n "$(PCB_FILE)" || (echo "未找到 $(KICAD_DIR)/*.kicad_pcb" && exit 1)
	@mkdir -p $(OUT_DIR)/render
	kicad-cli pcb export svg --layers "F.Cu,F.SilkS,F.Fab,Edge.Cuts" -o $(OUT_DIR)/render/top.svg "$(PCB_FILE)"
	kicad-cli pcb export svg --layers "B.Cu,B.SilkS,B.Fab,Edge.Cuts" -o $(OUT_DIR)/render/bottom.svg "$(PCB_FILE)"
	@echo "[OK] Rendered $(OUT_DIR)/render/{top,bottom}.svg"

release: check ## 导出嘉立创 4 层生产制造包 (Gerber + Drill + BOM + CPL + 下单核查清单) 到 releases/v0.1/
	python3 scripts/export_jlcpcb_release.py

lceda-zip: ## 无损导出隔离版 KiCad 8/9 兼容包供单向导入嘉立创 EDA 专业版 (不动原工程)
	python3 scripts/export_lceda_kicad_zip.py

enclosure: ## 运行参数化 build123d 外壳脚本并导出三维猴 STEP/STL 及渲染图
	.venv/bin/python mechanics/enclosure.py

fw-test: sync-pins ## 在本机 Linux 原生运行固件核心算法单元测试 (SHT40 CRC / 电池曲线 / EC11 解码)
	~/.local/bin/pio test -d firmware -e native

fw-build: sync-pins ## 编译 ESP32-S3-WROOM-1-N16R8 实机固件 (.bin)
	~/.local/bin/pio run -d firmware -e deskpod_v0_1

fw-flash: sync-pins ## 通过原生 USB-C 烧录正式版固件到 DeskPod
	~/.local/bin/pio run -d firmware -e deskpod_v0_1 -t upload

fw-hwtest-build: sync-pins ## 编译 11 步逐项硬件自检专用固件 (deskpod_hwtest)
	~/.local/bin/pio run -d firmware -e deskpod_hwtest

fw-hwtest-flash: sync-pins ## 首板上电烧录 11 步逐项硬件自检固件
	~/.local/bin/pio run -d firmware -e deskpod_hwtest -t upload

fw-monitor: ## 打开 115200 USB-CDC 串口监视器进行 Bring-up 自检
	~/.local/bin/pio device monitor -d firmware -b 115200

rs-test: sync-pins ## 运行 Rust 正式固件核心库单元测试 (cargo test)
	cargo test --manifest-path firmware-rs/Cargo.toml

rs-check: sync-pins ## 运行 Rust 静态检查与 Clippy 零警告门禁
	cargo clippy --manifest-path firmware-rs/Cargo.toml --all-targets -- -D warnings

rs-sim: sync-pins ## 启动 Linux 桌面交互模拟器 + 本地 Web 配置门户 (http://127.0.0.1:8088)
	cargo run --manifest-path firmware-rs/Cargo.toml -p deskpod-sim

rs-render: sync-pins ## 离线导出全部 6 个页面的 1:1 像素渲染图到 build/ui-preview/
	cargo run --manifest-path firmware-rs/Cargo.toml -p deskpod-sim -- --render-all build/ui-preview

rs-esp-build: sync-pins ## 编译 ESP32-S3-N16R8 真机 Rust 正式固件 (esp-idf-svc + TinyUSB)
	@test -f "$(HOME)/export-esp.sh" || (echo "请先运行 espup install --targets esp32s3 --std" && exit 1)
	source "$(HOME)/export-esp.sh" && cd firmware-rs/deskpod-esp32 && cargo build --release

rs-esp-flash: sync-pins ## 通过原生 USB-C 烧录 Rust 正式固件到 DeskPod 并打开监控串口
	@test -f "$(HOME)/export-esp.sh" || (echo "请先运行 espup install --targets esp32s3 --std" && exit 1)
	source "$(HOME)/export-esp.sh" && cd firmware-rs/deskpod-esp32 && cargo run --release

clean: ## 清理临时构建输出
	rm -rf $(OUT_DIR)
