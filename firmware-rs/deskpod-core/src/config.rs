use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct CityConfig {
    pub name: String,
    pub lat: f64,
    pub lon: f64,
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum KnobHidMode {
    Volume,
    Scroll,
    Zoom,
    Seek,
    Tabs,
    Disabled,
}

impl KnobHidMode {
    pub const ALL: [Self; 6] = [
        Self::Volume,
        Self::Scroll,
        Self::Zoom,
        Self::Seek,
        Self::Tabs,
        Self::Disabled,
    ];

    pub const fn label(self) -> &'static str {
        match self {
            Self::Volume => "VOLUME",
            Self::Scroll => "SCROLL",
            Self::Zoom => "ZOOM",
            Self::Seek => "SEEK",
            Self::Tabs => "TABS",
            Self::Disabled => "OFF",
        }
    }

    pub const fn hint(self) -> &'static str {
        match self {
            Self::Volume => "VOL- / VOL+",
            Self::Scroll => "UP / DOWN",
            Self::Zoom => "OUT / IN",
            Self::Seek => "REW / FWD",
            Self::Tabs => "PREV / NEXT",
            Self::Disabled => "DISABLED",
        }
    }

    pub fn next(self) -> Self {
        let idx = Self::ALL.iter().position(|&m| m == self).unwrap_or(0);
        Self::ALL[(idx + 1) % Self::ALL.len()]
    }

    pub fn prev(self) -> Self {
        let idx = Self::ALL.iter().position(|&m| m == self).unwrap_or(0);
        Self::ALL[(idx + Self::ALL.len() - 1) % Self::ALL.len()]
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct DeckKeyAction {
    /// Short 4-7 char uppercase label shown on keycap card & bottom bar.
    pub label: String,
    /// Human-readable combo hint (e.g. "MUTE", "CMD+SHIFT+M", "F5").
    pub combo: String,
    /// Standardized HID command token interpreted by TinyUSB layer.
    pub action: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct DeckProfile {
    pub name: String,
    pub knob_mode: KnobHidMode,
    pub keys: [DeckKeyAction; 3],
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum RgbUserMode {
    Auto,
    Solid,
    Off,
}

impl RgbUserMode {
    pub const fn label(self) -> &'static str {
        match self {
            Self::Auto => "AUTO",
            Self::Solid => "SOLID",
            Self::Off => "OFF",
        }
    }

    pub const fn next(self) -> Self {
        match self {
            Self::Auto => Self::Solid,
            Self::Solid => Self::Off,
            Self::Off => Self::Auto,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct PageVisibility {
    pub host: bool,
    pub focus: bool,
    pub deck: bool,
    pub info: bool,
}

impl Default for PageVisibility {
    fn default() -> Self {
        Self {
            host: true,
            focus: true,
            deck: true,
            info: true,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(default)]
pub struct DeskPodConfig {
    pub wifi_ssid: String,
    pub wifi_pass: String,
    pub hostname: String,
    pub timezone_offset_min: i16,
    pub cities: Vec<CityConfig>,
    pub active_city_idx: usize,
    pub market_symbols: Vec<String>,
    pub deck_profiles: Vec<DeckProfile>,
    pub active_deck_profile: usize,
    pub visible_pages: PageVisibility,
    pub brightness_usb: u8,
    pub brightness_bat: u8,
    pub rgb_mode: RgbUserMode,
    pub rgb_solid: [u8; 3],
    pub focus_work_min: u16,
    pub focus_break_min: u16,
    pub auto_sleep_min: u16,
}

impl Default for DeskPodConfig {
    fn default() -> Self {
        Self {
            wifi_ssid: String::new(),
            wifi_pass: String::new(),
            hostname: "deskpod".to_string(),
            timezone_offset_min: 480, // Asia/Shanghai UTC+8
            cities: vec![
                CityConfig {
                    name: "SHENZHEN".to_string(),
                    lat: 22.5431,
                    lon: 114.0579,
                },
                CityConfig {
                    name: "ZHANGPU".to_string(),
                    lat: 24.1170,
                    lon: 117.6137,
                },
                CityConfig {
                    name: "XIAMEN".to_string(),
                    lat: 24.4798,
                    lon: 118.0894,
                },
            ],
            active_city_idx: 0,
            market_symbols: vec![
                "USD/CNY".to_string(),
                "XAU/USD".to_string(),
                "BTC/USD".to_string(),
            ],
            deck_profiles: vec![
                DeckProfile {
                    name: "MEDIA".to_string(),
                    knob_mode: KnobHidMode::Volume,
                    keys: [
                        DeckKeyAction {
                            label: "PREV".to_string(),
                            combo: "TRACK -".to_string(),
                            action: "media:prev".to_string(),
                        },
                        DeckKeyAction {
                            label: "PLAY".to_string(),
                            combo: "PLAY/PAUS".to_string(),
                            action: "media:play_pause".to_string(),
                        },
                        DeckKeyAction {
                            label: "NEXT".to_string(),
                            combo: "TRACK +".to_string(),
                            action: "media:next".to_string(),
                        },
                    ],
                },
                DeckProfile {
                    name: "MEETING".to_string(),
                    knob_mode: KnobHidMode::Volume,
                    keys: [
                        DeckKeyAction {
                            label: "MIC".to_string(),
                            combo: "MUTE MIC".to_string(),
                            action: "key:ctrl+shift+m".to_string(),
                        },
                        DeckKeyAction {
                            label: "CAM".to_string(),
                            combo: "TOG CAM".to_string(),
                            action: "key:ctrl+shift+o".to_string(),
                        },
                        DeckKeyAction {
                            label: "HAND".to_string(),
                            combo: "RAISE".to_string(),
                            action: "key:ctrl+shift+k".to_string(),
                        },
                    ],
                },
                DeckProfile {
                    name: "DEV".to_string(),
                    knob_mode: KnobHidMode::Scroll,
                    keys: [
                        DeckKeyAction {
                            label: "BUILD".to_string(),
                            combo: "CTRL+SH+B".to_string(),
                            action: "key:ctrl+shift+b".to_string(),
                        },
                        DeckKeyAction {
                            label: "TERM".to_string(),
                            combo: "CTRL+`".to_string(),
                            action: "key:ctrl+grave".to_string(),
                        },
                        DeckKeyAction {
                            label: "MUTE".to_string(),
                            combo: "SYS MUTE".to_string(),
                            action: "media:mute".to_string(),
                        },
                    ],
                },
            ],
            active_deck_profile: 0,
            visible_pages: PageVisibility::default(),
            brightness_usb: 80,
            brightness_bat: 40,
            rgb_mode: RgbUserMode::Auto,
            rgb_solid: [0xFF, 0x5A, 0x1F],
            focus_work_min: 25,
            focus_break_min: 5,
            auto_sleep_min: 15,
        }
    }
}

impl DeskPodConfig {
    /// Sanitize values loaded from untrusted JSON / web portal.
    pub fn sanitize(&mut self) {
        if self.cities.is_empty() {
            self.cities = Self::default().cities;
        }
        if self.active_city_idx >= self.cities.len() {
            self.active_city_idx = 0;
        }
        for c in &mut self.cities {
            c.name = c.name.trim().to_uppercase();
            if c.name.is_empty() {
                c.name = "CITY".to_string();
            }
            if c.name.len() > 14 {
                c.name.truncate(14);
            }
        }
        if self.deck_profiles.is_empty() {
            self.deck_profiles = Self::default().deck_profiles;
        }
        if self.active_deck_profile >= self.deck_profiles.len() {
            self.active_deck_profile = 0;
        }
        self.brightness_usb = self.brightness_usb.clamp(10, 100);
        self.brightness_bat = self.brightness_bat.clamp(10, 100);
        self.focus_work_min = self.focus_work_min.clamp(5, 90);
        self.focus_break_min = self.focus_break_min.clamp(1, 30);
        self.auto_sleep_min = self.auto_sleep_min.clamp(1, 120);
        if self.hostname.trim().is_empty() {
            self.hostname = "deskpod".to_string();
        }
        self.market_symbols = self
            .market_symbols
            .iter()
            .map(|s| s.trim().to_uppercase())
            .filter(|s| !s.is_empty())
            .take(3)
            .collect();
        if self.market_symbols.is_empty() {
            self.market_symbols = Self::default().market_symbols;
        }
        self.timezone_offset_min = self.timezone_offset_min.clamp(-720, 840);
    }

    /// Return a copy safe for `GET /api/config` without exposing plaintext `wifi_pass`.
    pub fn redacted(&self) -> Self {
        let mut copy = self.clone();
        copy.wifi_pass.clear();
        copy
    }

    pub fn active_city(&self) -> &CityConfig {
        &self.cities[self.active_city_idx.min(self.cities.len() - 1)]
    }

    pub fn active_deck(&self) -> &DeckProfile {
        &self.deck_profiles[self.active_deck_profile.min(self.deck_profiles.len() - 1)]
    }

    pub fn active_deck_mut(&mut self) -> &mut DeckProfile {
        let idx = self.active_deck_profile.min(self.deck_profiles.len() - 1);
        &mut self.deck_profiles[idx]
    }
}
