# 硬件产品 AI 协同开发规范（KiCad + 嘉立创全链路）

本规范适用于 `~/work/hardware/` 下的所有个人硬件产品与学习项目，面向软件工程师背景，采用 **「Hardware-as-Code + KiCad 源代码仓 + 嘉立创真实供应链与制造」** 工作流。

---

## 1. 工作目录与 Git 仓库规范

- **本地工作根目录**：`~/work/hardware/`
- **远程 GitHub 命名空间**：`https://github.com/gengshenchen/`（SSH 地址：`git@github.com:gengshenchen/<project-name>.git`）
- **隔离红线（数据安全）**：
  - `~/work/hardware/` 根目录下可能存放既有公司/外部硬件资料（如 `E02_*`）。**严禁**在 `~/work/hardware/` 根目录执行 `git init`，**严禁**将 `E02_*` 或任何非个人项目文件加入个人仓库或推送到 GitHub。
  - 每个独立硬件项目必须建立独立子目录 `~/work/hardware/<project-slug>/` 并单独初始化 Git 仓库。
- **Git 提交习惯**：优先使用 `git rebase` 保持线性提交历史；不要提交 KiCad 临时备份目录（`*-backups/`、`*.lck`、`fp-info-cache`）与超大构建产物（除明确归档在 `releases/<tag>/` 的生产包外）。

### 标准项目 Monorepo 结构

```text
<project-slug>/
├── AGENTS.md           # 本规范副本（保证独立仓库自包含）
├── README.md           # 项目定位、功能框图、硬件版本履历、Bring-up 记录
├── Makefile            # 一键任务：check (ERC/DRC), render, step, release
├── spec/
│   ├── prd.md          # 产品需求、供电预算、尺寸约束、交互定义
│   ├── pins.yaml       # 引脚与总线分配（软硬件唯一真源 Single Source of Truth）
│   └── bom-plan.md     # 关键器件选型理由、立创料号 Cxxxxxx、基础库/扩展库核验
├── hardware/
│   ├── kicad/          # KiCad 10 主工程（.kicad_pro / .kicad_sch / .kicad_pcb）
│   ├── libs/           # easyeda2kicad 拉取的项目本地符号/封装/3D模型库
│   └── src/            # 可选：atopile / tscircuit / 生成脚本源码
├── mechanics/
│   ├── enclosure.py    # 参数化外壳脚本（build123d / CadQuery）或 OpenSCAD
│   ├── pcb_dims.json   # 从 KiCad 提取的板框、螺丝孔、USB/按键/屏幕坐标
│   └── export/         # 导出的 STL / STEP（用于嘉立创三维猴 3D 打印或 CNC）
├── firmware/           # 嵌入式固件（引脚头由 spec/pins.yaml 同步生成）
├── docs/               # Datasheet 摘录、设计评审记录、实测波形/排错笔记
└── releases/           # 按硬件版本号归档（如 v0.1/）：Gerber/BOM/CPL/STL
```

---

## 2. 工具链分工原则（KiCad vs 嘉立创生态）

| 工具 | 职责定位 | 原因 |
| :--- | :--- | :--- |
| **KiCad 10（`kicad` / `kicad-cli`）** | 硬件源代码仓库、AI 读写主战场、自动化 ERC/DRC CI 引擎 | 纯文本 S-Expression 格式，Git Diff 清晰，CLI 完备 |
| **立创商城 / `easyeda2kicad`** | 元器件包管理器（符号 + 封装 + 3D STEP + 真实库存/料号） | 避免 AI 凭空捏造封装，保证与国内贴片库一致 |
| **嘉立创 EDA 专业版（`lceda-pro`）** | 选型查库存、复现立创开源广场参考设计、快速简单 3D 外壳、单向核验下单 | 与嘉立创打板/SMT/三维猴生态无缝对接 |
| **嘉立创打板 / SMT / 三维猴** | PCB 制造、SMT 贴片组装、光敏树脂/尼龙 3D 打印与 CNC 外壳 | 国内打样快、成本低、一站式交付 |

- **单向流转原则**：禁止在 KiCad 与嘉立创 EDA 之间反复来回导入导出。
  - 主流程：立创选型（`Cxxxxxx`）→ `easyeda2kicad` 拉进 KiCad → KiCad 设计与 `kicad-cli` 检查 → 插件（`kicad-jlcpcb-tools` / `Fabrication Toolkit`）直出 Gerber/BOM/CPL 下单。
  - 辅助流程：若需使用嘉立创 EDA 内置 3D 外壳或一键下单，仅在 PCB 完成后**单向导入**嘉立创 EDA 专业版一次，并重新执行 DRC 核验。

---

## 3. 硬件设计硬性红线（AI 必须严格遵守）

### 3.1 元器件选型与封装红线
1. **严禁 AI 手写 PCB 封装焊盘坐标**：所有元器件必须先确定立创商城真实编号（`Cxxxxxx`），使用 `easyeda2kicad --full --lcsc_id=Cxxxxxx` 拉取符号、封装与 3D 模型到 `hardware/libs/`。
2. **嘉立创 SMT 基础库优先（严控换料费）**：
   - 电阻（优先 0603 便于手工排错；紧凑板可用 0402）、电容、常规二极管、LED、N-MOS/P-MOS、常见 LDO（如 AMS1117 / ME6211 / RT9013 等）**必须优先选用嘉立创 SMT 基础库料号**。
   - 如必须使用扩展库器件，AI 必须单独列出《扩展库清单及换料费说明》，经用户确认后方可采用。
3. **每个器件属性必须包含 `LCSC` 字段**：填入标准 `Cxxxxxx` 编号，避免 SMT 匹配人工错料。

### 3.2 原理图与电路安全红线（防冒烟 Checklist）
每次完成原理图设计或修改，AI 必须逐条核查并显式汇报：
- [ ] **供电树明确**：输入电压范围、最大峰值电流、LDO 压差与功耗散热（$P = (V_{in} - V_{out}) \times I$）、必要时选用 Buck DC-DC。
- [ ] **USB-C 接口合规**：作为受电端（Sink / UFP）时，**CC1 与 CC2 必须各自通过独立 5.1kΩ（1%）电阻下拉到 GND**（严禁 CC1/CC2 短接共用一颗电阻！否则 C-to-C 线无法供电）。
- [ ] **去耦电容完备**：芯片每个电源引脚就近配 100nF 陶瓷电容，电源入口与主控旁配 10µF–22µF 储能电容；注意电容耐压留 ≥ 2× 裕量（5V 选 ≥10V/16V，3.3V 选 ≥6.3V/10V）。
- [ ] **MCU 最小系统**：核对 BOOT / EN / RESET 上下拉与 RC 延时、Strapping 引脚电平冲突、晶振负载电容匹配、调试接口（USB / UART / SWD）与测试点（TP）预留。
- [ ] **总线与防护**：I2C 总线必须有上拉电阻（通常 4.7kΩ 到对应 IO 电压域，避免多处重复强上拉）；对外接口（USB、按键、外露引脚）考虑 ESD/TVS 保护；确认无 5V 灌入 3.3V 非耐压 IO。
- [ ] **软硬引脚同源**：核对原理图网络标号与 `spec/pins.yaml` 100% 一致。

### 3.3 PCB 布局布线与嘉立创工艺基线
- **默认工艺约束（适配嘉立创 2 层/4 层免费及常规打样）**：
  - 普通信号线宽/线距：≥ `0.15 mm`（6 mil，推荐 0.2 mm 更稳妥）
  - 电源线宽：`0.4 mm – 1.0 mm`（按载流核算，或使用铺铜/内电层）
  - 过孔：外径 ≥ `0.5 mm` / 孔径 ≥ `0.3 mm`（推荐 `0.6 mm / 0.3 mm`）
  - 走线/铜皮到板边距离：≥ `0.3 mm`（V-Cut 拼板 ≥ `0.5 mm`）
  - 丝印：字高 ≥ `0.8 mm`，线宽 ≥ `0.15 mm`，严禁压焊盘、严禁缺失极性标识（1 脚圆点、二极管阴极杠、正负极 `+`/`-`）
  - 4 层板推荐叠层：`F.Cu (Signal)` → `In1.Cu (完整 GND)` → `In2.Cu (Power/Signal)` → `B.Cu (Signal)`
- **人机分工边界**：AI 可辅助生成布局建议、检查脚本、自动布线低速线；但 **DC-DC 功率环路、USB 差分对、Wi-Fi/BLE 射频天线净空区、晶振** 必须由 AI 输出《关键布局审查清单》，由用户在 KiCad 中最终确认。

### 3.4 自动化验证门禁（Hardware CI）
发板或打标签前必须全部通过：
1. `kicad-cli sch erc --exit-code-violations` → **0 Error**（所有 Warning 需逐条说明原因并确认可接受）
2. `kicad-cli pcb drc --exit-code-violations` → **0 Error**（禁止屏蔽未解释的间距/未连接报错）
3. `kicad-cli pcb export step` → 生成整板 3D 模型用于结构干涉验证
4. 导出顶/底层渲染图（SVG/PNG）→ AI 视觉复核丝印重叠、接口朝向、板边干涉与极性标记

### 3.5 嘉立创打板与 SMT 贴片防坑清单
1. **辅助轴原点**：在 KiCad PCB 中必须将「辅助轴原点（Auxiliary Axis Origin）」设置在板框左下角，导出坐标时勾选基于辅助轴原点。
2. **坐标文件规范**：严格「一位号一行」，不得合并单元格；优先用 `kicad-jlcpcb-tools` 或 `Fabrication Toolkit` 插件一键导出 Gerber + BOM + CPL。
3. **极性/旋转角终审**：下单并提交 SMT 后，**必须在嘉立创订单页面核对 3D 贴片预览与付款后的 DFM 审核图**，逐一核对芯片 1 脚、LED/二极管阴极、电解/钽电容极性方向。

### 3.6 外壳与结构设计规范（三维猴 3D 打印 / CNC）
1. **坐标驱动**：外壳脚本（`build123d` / `CadQuery` / `OpenSCAD`）必须引用 `mechanics/pcb_dims.json` 及 PCB 导出的 `.step` 模型，严禁手拍脑袋填接口坐标。
2. **公差与壁厚**：
   - 嘉立创三维猴光敏树脂 / 尼龙 / FDM 打印：单边装配间隙预留 **`0.25–0.30 mm`**；壁厚建议 **`1.6–2.0 mm`**（薄壁易翘曲开裂）。
   - 螺丝柱与固定：优先考虑 M2 / M2.5 热熔螺母柱、自攻柱或卡扣，预留足够壁厚防开裂。
   - **外部插头避让**：Type-C、耳机口、TF 卡槽开孔不仅要匹配板载插座金属壳，还必须按常见数据线胶壳尺寸留出沉台或外扩开口（通常宽 ≥ 12 mm、高 ≥ 7 mm 沉台或插座贴近外壁）。

---

## 4. 面向软件工程师的 AI 教学与协作约定

- **先讲原理再动手**：每次推荐芯片、计算阻容值、设定布线规则或结构公差时，简明解释：
  1. **软件类比**（帮助建立直觉，例如：去耦电容 ≈ 本地 L1 Cache，地平面 ≈ 统一参考基准）；
  2. **物理原理**（为什么要这么做，省掉或算错会出现什么真实故障现象）；
  3. **验收标准**（怎么用工具或万用表验证它真的工作正常）。
- **分步确认，不盲目跳步**：遵循 `PRD/选型 → 原理图/ERC → PCB/DRC → 制造包/DFM → 外壳/干涉检查 → 上电 Bring-up/固件` 六阶段，每进入下一阶段前做一次简短复盘。
