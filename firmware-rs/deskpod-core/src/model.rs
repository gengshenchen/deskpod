use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PageId {
    Desk,
    Host,
    Focus,
    Deck,
    Info,
    Sys,
}

impl PageId {
    pub const ALL: [Self; 6] = [
        Self::Desk,
        Self::Host,
        Self::Focus,
        Self::Deck,
        Self::Info,
        Self::Sys,
    ];

    pub const fn short_tag(self) -> &'static str {
        match self {
            Self::Desk => "DESK",
            Self::Host => "HOST/AI",
            Self::Focus => "FOCUS",
            Self::Deck => "DECK",
            Self::Info => "INFO",
            Self::Sys => "SYS",
        }
    }

    pub const fn slug(self) -> &'static str {
        match self {
            Self::Desk => "01_desk",
            Self::Host => "02_host_ai",
            Self::Focus => "03_focus",
            Self::Deck => "04_deck",
            Self::Info => "05_info",
            Self::Sys => "06_sys",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum WeatherKind {
    Clear,
    PartlyCloudy,
    Cloudy,
    Fog,
    Rain,
    Snow,
    Storm,
}

impl WeatherKind {
    /// Convert Open-Meteo WMO weather interpretation code into clean icon category.
    pub const fn from_wmo(code: u8) -> Self {
        match code {
            0 => Self::Clear,
            1 | 2 => Self::PartlyCloudy,
            3 => Self::Cloudy,
            45 | 48 => Self::Fog,
            51..=67 | 80..=82 => Self::Rain,
            71..=77 | 85 | 86 => Self::Snow,
            95..=99 => Self::Storm,
            _ => Self::Cloudy,
        }
    }

    pub const fn label(self) -> &'static str {
        match self {
            Self::Clear => "CLEAR",
            Self::PartlyCloudy => "P.CLOUDY",
            Self::Cloudy => "CLOUDY",
            Self::Fog => "FOG",
            Self::Rain => "RAIN",
            Self::Snow => "SNOW",
            Self::Storm => "STORM",
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DayForecast {
    pub day_label: String, // e.g. "MON", "TUE", "WED"
    pub kind: WeatherKind,
    pub temp_max_c: f32,
    pub temp_min_c: f32,
    pub pop_pct: u8,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CityWeather {
    pub city_name: String,
    pub temp_c: f32,
    pub feels_like_c: f32,
    pub humidity_pct: u8,
    pub wind_kmh: f32,
    pub kind: WeatherKind,
    pub daily: [DayForecast; 3],
    pub updated_label: String,
    pub valid: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MarketQuote {
    pub symbol: String, // "USD/CNY"
    pub name: String,   // "FX RATE"
    pub price: f64,
    pub decimals: u8,
    pub change_pct: f32,
    pub sparkline: [f32; 12],
    pub cached: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum NotifyLevel {
    Info,
    Running,
    Waiting,
    Success,
    Error,
}

impl NotifyLevel {
    pub const fn badge(self) -> &'static str {
        match self {
            Self::Info => "INFO",
            Self::Running => "RUN",
            Self::Waiting => "WAIT",
            Self::Success => "DONE",
            Self::Error => "ERR",
        }
    }

    pub const fn default_rgb(self) -> [u8; 3] {
        match self {
            Self::Info => [0x38, 0xBD, 0xF8],
            Self::Running => [0x38, 0xBD, 0xF8],
            Self::Waiting => [0xF5, 0x9E, 0x0B],
            Self::Success => [0x22, 0xC5, 0x5E],
            Self::Error => [0xEF, 0x44, 0x44],
        }
    }

    /// Urgency priority for multi-agent auto-focus (`ERR > WAIT > RUN > DONE > INFO`).
    pub const fn priority(self) -> u8 {
        match self {
            Self::Error => 4,
            Self::Waiting => 3,
            Self::Running => 2,
            Self::Success => 1,
            Self::Info => 0,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HostNotification {
    /// Optional stable agent/session identifier (e.g. `"agy:deskpod"`, `"claude:api"`).
    /// When present, incoming notifications upsert this slot in place instead of duplicating.
    #[serde(default)]
    pub id: Option<String>,
    pub title: String,
    pub msg: String,
    pub progress: Option<u8>,
    pub level: NotifyLevel,
    pub rgb: Option<[u8; 3]>,
    pub time_label: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum FocusMode {
    Work,
    Break,
}

impl FocusMode {
    pub const fn label(self) -> &'static str {
        match self {
            Self::Work => "WORK",
            Self::Break => "BREAK",
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FocusState {
    pub mode: FocusMode,
    pub running: bool,
    pub finished: bool,
    pub remaining_sec: u32,
    pub total_sec: u32,
    pub completed_sessions: u16,
}

impl FocusState {
    pub fn new(work_min: u16) -> Self {
        let sec = (work_min as u32) * 60;
        Self {
            mode: FocusMode::Work,
            running: false,
            finished: false,
            remaining_sec: sec,
            total_sec: sec.max(60),
            completed_sessions: 0,
        }
    }

    pub fn progress_pct(&self) -> u8 {
        if self.total_sec == 0 {
            return 0;
        }
        let elapsed = self.total_sec.saturating_sub(self.remaining_sec);
        ((elapsed * 100) / self.total_sec).min(100) as u8
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum InfoSubView {
    Weather3Day,
    Markets,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SysItem {
    Brightness,
    RgbMode,
    DeckKnob,
    AutoSleep,
    WifiStatus,
}

impl SysItem {
    pub const ALL: [Self; 5] = [
        Self::Brightness,
        Self::RgbMode,
        Self::DeckKnob,
        Self::AutoSleep,
        Self::WifiStatus,
    ];
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct PowerState {
    pub vsys_mv: u32,
    pub soc_pct: u8,
    pub usb_present: bool,
    pub ext_pwr_on: bool,
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct IndoorEnv {
    pub temp_c: f32,
    pub rh_pct: f32,
    pub valid: bool,
}

impl IndoorEnv {
    /// Simple thermal comfort tag for Braun pill indicator.
    pub fn comfort_tag(&self) -> &'static str {
        if !self.valid {
            return "N/A";
        }
        if (20.0..=26.5).contains(&self.temp_c) && (35.0..=65.0).contains(&self.rh_pct) {
            "IDEAL"
        } else if self.rh_pct > 70.0 {
            "HUMID"
        } else if self.rh_pct < 30.0 {
            "DRY"
        } else if self.temp_c > 28.0 {
            "WARM"
        } else {
            "COOL"
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ClockTime {
    pub hour: u8,
    pub minute: u8,
    pub second: u8,
    pub weekday: String, // "MON"
    pub day: u8,
    pub month: String, // "NOV"
    pub synced: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WifiState {
    pub connected: bool,
    pub ap_mode: bool,
    pub ssid: String,
    pub ip: String,
    pub rssi_dbm: i8,
}
