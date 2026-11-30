# DeskPod V1.0 — Rust 正式业务固件规格说明书（Software & UX Spec）

> **状态**：已定稿（硬件 V0.1 冻结，对应 `spec/pins.yaml`）
> **技术栈**：Rust (`esp-idf-svc` 方案 B：Rust `std` + 官方 C ESP-IDF 底座) + `embedded-graphics` + Linux 桌面交互模拟器
> **产测兼容**：既有 C++ 11 项逐项硬件自检固件（`firmware/` 下 `[env:deskpod_hwtest]`）永久保留用于收货验板；正式业务固件独立位于 `firmware-rs/` Cargo Workspace。

---

## 1. 系统分层架构

```text
firmware-rs/
├── Cargo.toml            # Host Workspace (deskpod-core, deskpod-ui, deskpod-sim)
├── web/
│   └── index.html        # 单文件内嵌配置网页（零外部 CDN，Braun 暗黑风，gzip 后 ~5 KB）
├── deskpod-core/         # 纯 Rust 业务内核（引脚契约、配置、6 页状态机、番茄钟、RGB、天气/行情模型）
├── deskpod-ui/           # 纯 Rust embedded-graphics 280×240 渲染引擎（板端与模拟器 100% 共享像素渲染）
├── deskpod-sim/          # Linux 桌面交互模拟器（实体外观 + 3 RGB 灯 + 键盘/滚轮 + 本地 Web 配置与 Webhook 联调）
└── deskpod-esp32/        # ESP32-S3-N16R8 真机固件（esp-idf-svc：ST7789 DMA、SHT40、WS2812、USB HID+CDC、Wi-Fi、HTTP Web）
```

### 软硬件唯一真源（Single Source of Truth）
* 引脚定义统一维护在 `spec/pins.yaml`，执行 `make sync-pins` 同时生成：
  * `firmware/include/deskpod_pins.h`（C++ 11 项产测固件）
  * `firmware-rs/deskpod-core/src/pins.rs`（Rust `pub const PIN_*: u8` + 编译期 `const _: () = assert!(...)` 拦截 N16R8 禁用的 `GPIO35/36/37/45/46`）

---

## 2. 物理交互契约（全机一致、零冲突）

DeskPod 正面提供 **3 颗热插拔机械轴（`K1 / K2 / K3`）** 与 **1 颗可按压旋转编码器（`EC11`）**。

* **全局铁律（任何页面绝不冲突）**：
  * **`EC11` 短按**：切换到下一个已启用的页面。
  * **`EC11` 长按（≥ 800 ms）**：息屏 / 进入低功耗待机（再次按任意键或拧旋钮唤醒）。
  * **`K1 / K2 / K3`**：100% 专供当前页面业务动作；屏幕底部 3 个胶囊标签物理位置正对下方 3 颗机械轴，实时显示当前键位英文功能名。
  * **`EC11` 旋转**：调节当前页的核心顺手参数。

| 页面 | ID | `EC11` 旋转 | `K1`（左键） | `K2`（中键） | `K3`（右键） |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. 桌面主页** | `DESK` | **切换预设城市天气** (`SHENZHEN ⇄ ZHANGPU ⇄ XIAMEN`) | `SYNC` 刷新天气 | `FOCUS` 快捷跳专注钟 | `DIM` 循环亮度 (30/70/100%) |
| **2. AI / 构建看板** | `HOST` | 翻阅历史推送卡片（最多缓存 8 条） | `OK` 回传确认事件 | `NEXT` 下一条通知 | `CLEAR` 清除当前卡片 |
| **3. 物理番茄钟** | `FOCUS` | 5 分钟步进调整倒计时（5–90 min） | `RESET` 重置本轮 | `START / PAUSE` 启停 | `MODE` 切换 `WORK / BREAK` |
| **4. USB 控制台** | `DECK` | 执行网页绑定的 HID 旋钮动作 (`VOLUME/SCROLL/ZOOM/SEEK/TABS`) | 宏键 1（随预设切换） | 宏键 2（随预设切换） | 宏键 3（长按切预设组） |
| **5. 联网信息卡** | `INFO` | 切换子视图（`3-DAY WEATHER` ⇄ `MARKETS`） | 切城市 / 切主标的 | `SYNC` 立即拉取 | `VIEW` 切换子视图 |
| **6. 系统设置** | `SYS` | 上下滚动选中设置项 | `DEC` 减少/切换 | `SET` 确认/开关 | `SLEEP` 进入安全深睡 |

> **页面可隐藏**：任何非必需页面（如 `DECK`、`INFO`）均可在网页配置中勾选隐藏，短按 `EC11` 将自动跳过。

---

## 3. 视觉系统（Braun / Nothing 工业极简暗黑风）

* **分辨率与方向**：`280 × 240` 横屏，`Rgb565` 帧缓冲（真机放 8MB PSRAM 双缓冲 + SPI DMA 零撕裂）。
* **纯英文 / 数字极简排版**：彻底避免中文字库闪存膨胀，所有信息通过超大粗体数字、清晰大写英文标签与几何矢量图标表达。
* **色彩规范**：
  * 主背景：`#0A0C10`（深黑）
  * 卡片底色：`#141820`，1px 极细描边 `#242B38`
  * 主文字 / 超大数字：`#F4F6FA`（高对比纯白）
  * 次级标注：`#7D889C`（冷静灰）
  * Braun 信号橙：`#FF5A1F`（核心强调 / 晴天 / 选中高亮 / 活跃状态）
  * 冰青色：`#38BDF8`（湿度 / USB / 网络 / 专注状态）
  * 信号绿：`#22C55E`（正常 / 上涨 / 休息 / 完成）
  * 警告琥珀：`#F59E0B`（番茄钟最后 60 秒 / 等待审批）
  * 信号红：`#EF4444`（错误 / 下跌 / 低电量）
* **三段式画面网格**：
  * 顶栏 `y = 0..25`：当前页面标识 + 6 页指示点 + Wi-Fi/USB/电池角标
  * 内容区 `y = 28..208`（180 px）：圆角卡片与核心仪表
  * 底栏 `y = 212..236`（24 px）：三等分圆角胶囊，直接对应实体 `K1 | K2 | K3`

---

## 4. 数据源、网页配置与通信协议

### 4.1 天气预报与默认城市（Open-Meteo，免费免 Key）
* API：`https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=Asia%2FShanghai&forecast_days=3`
* 默认内置 3 个预设城市（可在网页自由增删，网页支持 Open-Meteo Geocoding 自动查坐标）：
  1. `SHENZHEN`（深圳）：`22.5431, 114.0579`
  2. `ZHANGPU`（福建漳浦）：`24.1170, 117.6137`
  3. `XIAMEN`（厦门）：`24.4798, 118.0894`

### 4.2 金融 / 汇率看盘（独立联网，免 PC 软件）
* 默认关注 3 项极简标的（可在网页自定义）：`USD/CNY`（汇率）、`XAU/USD`（现货黄金）、`BTC/USD`（加密指数）。
* 机内周期拉取免 Key 公开 JSON 报价源并计算涨跌幅，断网时保留上次缓存值并标 `CACHED`。

### 4.3 三合一配置与内嵌 Web Portal
* **首次无网 / 配网模式**：自动开启 SoftAP `DeskPod-Setup` + Captive Portal DNS（劫持至 `192.168.4.1`），手机连接后自动弹出配置页。
* **日常联网模式**：广播 mDNS `http://deskpod.local`（`SYS` 页同步显示 IP）。
* **内嵌单文件网页**：`firmware-rs/web/index.html`（无外部 CDN，gzip 压缩后由 `include_bytes!` 编入 Flash）。
* **统一 HTTP / USB-CDC API**：
  * `GET /` — Web 设置门户页面
  * `GET /api/config` — 获取完整 JSON 配置
  * `POST /api/config` — 更新配置并持久化至 Flash（NVS/LittleFS），立即热生效
  * `POST /api/notify` — 推送 AI Agent / 编译进度卡片（`{"id","title","msg","progress","level","rgb"}`）；带 `id` 时按 Agent 会话**原地 Upsert 更新不刷屏**，按紧急度自动排序（`ERR > WAIT > RUN > DONE`），且多 Agent 并发时顶部 3 颗 RGB 灯 1 对 1 映射前 3 个 Agent 状态；仓库提供零阻塞 Hook 脚本 `scripts/deskpod-notify.sh`。
  * `GET /api/status` — 获取实时硬件与传感遥测快照（温度、湿度、电量、当前页面、按键事件）

### 4.4 混合双模供电与 USB 复合设备
* **插 USB-C 时**：ESP32-S3 原生 USB-OTG 运行 TinyUSB Composite（**USB HID 键盘 + 多媒体控制 + USB-CDC 串口** 共存），电脑免驱识别。
* **拔掉 USB-C 时**：硬件 Power Path 0 ms 切至锂电池，软件检测 `USB_DET_N = HIGH` 自动将背光降至节能档（可配置）并在空闲超时后自动息屏 / 进入安全深度休眠（关断 `3V3_EXT` 防倒灌）。
