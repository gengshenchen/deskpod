use crate::config::{DeskPodConfig, KnobHidMode, RgbUserMode};
use crate::model::{
    CityWeather, ClockTime, DayForecast, FocusMode, FocusState, HostNotification, IndoorEnv,
    InfoSubView, MarketQuote, NotifyLevel, PageId, PowerState, SysItem, WeatherKind, WifiState,
};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum InputEvent {
    K1Press,
    K2Press,
    K3Press,
    K3LongPress,
    EncRotate(i8), // +1 CW, -1 CCW
    EncShortPress,
    EncLongPress,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum AppEffect {
    SetBacklight(u8),
    SyncWeather(usize),
    SyncMarkets,
    SendHidKey { action: String, label: String },
    SendHidKnob { mode: KnobHidMode, delta: i8 },
    SendHostFeedback { action: String, title: String },
    SaveConfig,
    EnterDeepSleep,
}

#[derive(Debug, Clone)]
pub struct DeskPodApp {
    pub config: DeskPodConfig,
    pub page: PageId,
    pub screen_asleep: bool,
    pub backlight_pct: u8,
    pub clock: ClockTime,
    pub power: PowerState,
    pub indoor: IndoorEnv,
    pub wifi: WifiState,
    pub weather_by_city: Vec<CityWeather>,
    pub markets: Vec<MarketQuote>,
    pub notifications: Vec<HostNotification>,
    pub active_notif_idx: usize,
    pub focus: FocusState,
    pub info_view: InfoSubView,
    pub sys_selected_idx: usize,
    /// Last pressed key index (0..=2) & highlight countdown ticks for visual feedback on DECK.
    pub deck_last_key: Option<(usize, u8)>,
    pub deck_last_knob: Option<(i8, u8)>,
    /// Status toast message shown briefly in UI.
    pub toast: Option<(String, u8)>,
}

impl DeskPodApp {
    pub fn new(mut config: DeskPodConfig) -> Self {
        config.sanitize();
        let bl = config.brightness_usb;
        let focus = FocusState::new(config.focus_work_min);
        let weather_by_city = config
            .cities
            .iter()
            .map(|c| CityWeather {
                city_name: c.name.clone(),
                temp_c: 0.0,
                feels_like_c: 0.0,
                humidity_pct: 0,
                wind_kmh: 0.0,
                kind: WeatherKind::Cloudy,
                daily: [
                    DayForecast {
                        day_label: "T+0".into(),
                        kind: WeatherKind::Cloudy,
                        temp_max_c: 0.0,
                        temp_min_c: 0.0,
                        pop_pct: 0,
                    },
                    DayForecast {
                        day_label: "T+1".into(),
                        kind: WeatherKind::Cloudy,
                        temp_max_c: 0.0,
                        temp_min_c: 0.0,
                        pop_pct: 0,
                    },
                    DayForecast {
                        day_label: "T+2".into(),
                        kind: WeatherKind::Cloudy,
                        temp_max_c: 0.0,
                        temp_min_c: 0.0,
                        pop_pct: 0,
                    },
                ],
                updated_label: "--:--".into(),
                valid: false,
            })
            .collect();

        Self {
            config,
            page: PageId::Desk,
            screen_asleep: false,
            backlight_pct: bl,
            clock: ClockTime {
                hour: 0,
                minute: 0,
                second: 0,
                weekday: "MON".into(),
                day: 1,
                month: "JAN".into(),
                synced: false,
            },
            power: PowerState {
                vsys_mv: 4650,
                soc_pct: 92,
                usb_present: true,
                ext_pwr_on: true,
            },
            indoor: IndoorEnv {
                temp_c: 24.4,
                rh_pct: 51.0,
                valid: true,
            },
            wifi: WifiState {
                connected: false,
                ap_mode: true,
                ssid: "DeskPod-Setup".into(),
                ip: "192.168.4.1".into(),
                rssi_dbm: -45,
            },
            weather_by_city,
            markets: Vec::new(),
            notifications: Vec::new(),
            active_notif_idx: 0,
            focus,
            info_view: InfoSubView::Weather3Day,
            sys_selected_idx: 0,
            deck_last_key: None,
            deck_last_knob: None,
            toast: None,
        }
    }

    /// Rich realistic demo data for the Linux desktop simulator and UI previews.
    pub fn demo_populated() -> Self {
        let cfg = DeskPodConfig {
            wifi_ssid: "Studio-5G".into(),
            ..Default::default()
        };
        let mut app = Self::new(cfg);

        app.clock = ClockTime {
            hour: 17,
            minute: 35,
            second: 42,
            weekday: "MON".into(),
            day: 30,
            month: "NOV".into(),
            synced: true,
        };
        app.wifi = WifiState {
            connected: true,
            ap_mode: false,
            ssid: "Studio-5G".into(),
            ip: "192.168.1.88".into(),
            rssi_dbm: -52,
        };
        app.indoor = IndoorEnv {
            temp_c: 24.6,
            rh_pct: 52.0,
            valid: true,
        };
        app.power = PowerState {
            vsys_mv: 4650,
            soc_pct: 94,
            usb_present: true,
            ext_pwr_on: true,
        };

        app.weather_by_city = vec![
            CityWeather {
                city_name: "SHENZHEN".into(),
                temp_c: 23.4,
                feels_like_c: 24.1,
                humidity_pct: 58,
                wind_kmh: 11.2,
                kind: WeatherKind::Clear,
                daily: [
                    DayForecast {
                        day_label: "MON".into(),
                        kind: WeatherKind::Clear,
                        temp_max_c: 25.0,
                        temp_min_c: 18.0,
                        pop_pct: 5,
                    },
                    DayForecast {
                        day_label: "TUE".into(),
                        kind: WeatherKind::PartlyCloudy,
                        temp_max_c: 24.0,
                        temp_min_c: 17.0,
                        pop_pct: 20,
                    },
                    DayForecast {
                        day_label: "WED".into(),
                        kind: WeatherKind::Rain,
                        temp_max_c: 21.0,
                        temp_min_c: 16.0,
                        pop_pct: 75,
                    },
                ],
                updated_label: "17:30".into(),
                valid: true,
            },
            CityWeather {
                city_name: "ZHANGPU".into(),
                temp_c: 20.8,
                feels_like_c: 20.2,
                humidity_pct: 64,
                wind_kmh: 14.5,
                kind: WeatherKind::PartlyCloudy,
                daily: [
                    DayForecast {
                        day_label: "MON".into(),
                        kind: WeatherKind::PartlyCloudy,
                        temp_max_c: 22.0,
                        temp_min_c: 15.0,
                        pop_pct: 15,
                    },
                    DayForecast {
                        day_label: "TUE".into(),
                        kind: WeatherKind::Clear,
                        temp_max_c: 23.0,
                        temp_min_c: 14.0,
                        pop_pct: 5,
                    },
                    DayForecast {
                        day_label: "WED".into(),
                        kind: WeatherKind::Cloudy,
                        temp_max_c: 20.0,
                        temp_min_c: 14.0,
                        pop_pct: 35,
                    },
                ],
                updated_label: "17:30".into(),
                valid: true,
            },
            CityWeather {
                city_name: "XIAMEN".into(),
                temp_c: 21.2,
                feels_like_c: 20.9,
                humidity_pct: 66,
                wind_kmh: 16.8,
                kind: WeatherKind::Rain,
                daily: [
                    DayForecast {
                        day_label: "MON".into(),
                        kind: WeatherKind::Rain,
                        temp_max_c: 22.0,
                        temp_min_c: 16.0,
                        pop_pct: 65,
                    },
                    DayForecast {
                        day_label: "TUE".into(),
                        kind: WeatherKind::PartlyCloudy,
                        temp_max_c: 23.0,
                        temp_min_c: 15.0,
                        pop_pct: 15,
                    },
                    DayForecast {
                        day_label: "WED".into(),
                        kind: WeatherKind::Clear,
                        temp_max_c: 24.0,
                        temp_min_c: 16.0,
                        pop_pct: 10,
                    },
                ],
                updated_label: "17:30".into(),
                valid: true,
            },
        ];

        app.markets = vec![
            MarketQuote {
                symbol: "USD/CNY".into(),
                name: "FX SPOT".into(),
                price: 7.2435,
                decimals: 4,
                change_pct: 0.14,
                sparkline: [7.21, 7.22, 7.22, 7.23, 7.22, 7.23, 7.24, 7.23, 7.24, 7.24, 7.24, 7.2435],
                cached: false,
            },
            MarketQuote {
                symbol: "XAU/USD".into(),
                name: "GOLD OZ".into(),
                price: 2658.40,
                decimals: 1,
                change_pct: 0.82,
                sparkline: [2620.0, 2628.0, 2624.0, 2633.0, 2641.0, 2638.0, 2645.0, 2649.0, 2652.0, 2650.0, 2655.0, 2658.4],
                cached: false,
            },
            MarketQuote {
                symbol: "BTC/USD".into(),
                name: "CRYPTO".into(),
                price: 96420.0,
                decimals: 0,
                change_pct: -1.25,
                sparkline: [98100.0, 97800.0, 97900.0, 97400.0, 97100.0, 97300.0, 96900.0, 96800.0, 96600.0, 96700.0, 96500.0, 96420.0],
                cached: false,
            },
        ];

        app.notifications = vec![
            HostNotification {
                id: Some("claude:backend".into()),
                title: "CLAUDE · BACKEND".into(),
                msg: "Waiting approval: run cargo test --release".into(),
                progress: Some(75),
                level: NotifyLevel::Waiting,
                rgb: None,
                time_label: "17:35".into(),
            },
            HostNotification {
                id: Some("agy:deskpod".into()),
                title: "AGY · DESKPOD".into(),
                msg: "Rust UI crate compiled (0 warn). Ready for review.".into(),
                progress: Some(85),
                level: NotifyLevel::Running,
                rgb: None,
                time_label: "17:34".into(),
            },
            HostNotification {
                id: Some("codex:web".into()),
                title: "CODEX · WEB".into(),
                msg: "PR #18 passed all 24 CI checks.".into(),
                progress: Some(100),
                level: NotifyLevel::Success,
                rgb: None,
                time_label: "17:28".into(),
            },
        ];

        app.focus = FocusState {
            mode: FocusMode::Work,
            running: true,
            finished: false,
            remaining_sec: 18 * 60 + 42,
            total_sec: 25 * 60,
            completed_sessions: 3,
        };

        app
    }

    pub fn enabled_pages(&self) -> Vec<PageId> {
        let mut pages = vec![PageId::Desk];
        if self.config.visible_pages.host {
            pages.push(PageId::Host);
        }
        if self.config.visible_pages.focus {
            pages.push(PageId::Focus);
        }
        if self.config.visible_pages.deck {
            pages.push(PageId::Deck);
        }
        if self.config.visible_pages.info {
            pages.push(PageId::Info);
        }
        pages.push(PageId::Sys);
        pages
    }

    pub fn active_weather(&self) -> Option<&CityWeather> {
        let idx = self.config.active_city_idx;
        self.weather_by_city.get(idx).or_else(|| self.weather_by_city.first())
    }

    pub fn active_notification(&self) -> Option<&HostNotification> {
        if self.notifications.is_empty() {
            return None;
        }
        self.notifications.get(self.active_notif_idx.min(self.notifications.len() - 1))
    }

    /// Upsert a notification by `id` (when set), sort by urgency (`ERR > WAIT > RUN > DONE`),
    /// and auto-focus the most urgent slot so blocked agents immediately surface.
    pub fn push_notification(&mut self, mut notif: HostNotification) {
        if let Some(ref raw_id) = notif.id {
            let clean = raw_id.trim().to_lowercase();
            notif.id = if clean.is_empty() { None } else { Some(clean) };
        }
        if let Some(ref id) = notif.id {
            self.notifications
                .retain(|n| n.id.as_deref().map(|s| !s.eq_ignore_ascii_case(id)).unwrap_or(true));
        }
        let incoming_priority = notif.level.priority();
        self.notifications.insert(0, notif);
        // Stable sort by urgency descending; within equal urgency, newest stays first.
        self.notifications
            .sort_by(|a, b| b.level.priority().cmp(&a.level.priority()));
        if self.notifications.len() > 8 {
            self.notifications.truncate(8);
        }
        self.active_notif_idx = 0;
        // Auto-switch to HOST/AI when an urgent alert arrives or already on HOST/AI
        if self.config.visible_pages.host
            && (incoming_priority >= NotifyLevel::Waiting.priority()
                || self.page == PageId::Host
                || self.notifications.len() == 1)
        {
            self.page = PageId::Host;
        }
        self.screen_asleep = false;
    }

    pub fn apply_config(&mut self, mut new_cfg: DeskPodConfig) {
        // Preserve stored Wi-Fi password if caller submitted blank password for the same SSID
        if new_cfg.wifi_pass.is_empty()
            && !self.config.wifi_pass.is_empty()
            && new_cfg.wifi_ssid == self.config.wifi_ssid
        {
            new_cfg.wifi_pass = self.config.wifi_pass.clone();
        }
        new_cfg.sanitize();
        // Rebuild weather slots while preserving cached weather for matching city names.
        let old_weather = self.weather_by_city.clone();
        self.weather_by_city = new_cfg
            .cities
            .iter()
            .map(|c| {
                old_weather
                    .iter()
                    .find(|w| w.city_name.eq_ignore_ascii_case(&c.name))
                    .cloned()
                    .unwrap_or_else(|| CityWeather {
                        city_name: c.name.clone(),
                        temp_c: 22.0,
                        feels_like_c: 22.0,
                        humidity_pct: 55,
                        wind_kmh: 10.0,
                        kind: WeatherKind::PartlyCloudy,
                        daily: [
                            DayForecast {
                                day_label: "T+0".into(),
                                kind: WeatherKind::PartlyCloudy,
                                temp_max_c: 24.0,
                                temp_min_c: 17.0,
                                pop_pct: 15,
                            },
                            DayForecast {
                                day_label: "T+1".into(),
                                kind: WeatherKind::Clear,
                                temp_max_c: 25.0,
                                temp_min_c: 17.0,
                                pop_pct: 10,
                            },
                            DayForecast {
                                day_label: "T+2".into(),
                                kind: WeatherKind::Cloudy,
                                temp_max_c: 22.0,
                                temp_min_c: 16.0,
                                pop_pct: 30,
                            },
                        ],
                        updated_label: "WAIT".into(),
                        valid: false,
                    })
            })
            .collect();

        // Sync market watchlist rows with updated market_symbols
        let old_markets = self.markets.clone();
        self.markets = new_cfg
            .market_symbols
            .iter()
            .map(|sym| {
                old_markets
                    .iter()
                    .find(|m| m.symbol.eq_ignore_ascii_case(sym))
                    .cloned()
                    .unwrap_or_else(|| default_placeholder_quote(sym))
            })
            .collect();

        // Update idle Pomodoro preset duration immediately
        if !self.focus.running {
            let mins = match self.focus.mode {
                FocusMode::Work => new_cfg.focus_work_min,
                FocusMode::Break => new_cfg.focus_break_min,
            };
            self.focus.total_sec = (mins as u32) * 60;
            self.focus.remaining_sec = self.focus.total_sec;
            self.focus.finished = false;
        }

        self.backlight_pct = if self.power.usb_present {
            new_cfg.brightness_usb
        } else {
            new_cfg.brightness_bat
        };
        self.config = new_cfg;
        if !self.enabled_pages().contains(&self.page) {
            self.page = PageId::Desk;
        }
        self.set_toast("CONFIG SAVED");
    }

    pub fn set_toast(&mut self, msg: impl Into<String>) {
        self.toast = Some((msg.into(), 3));
    }

    /// Call once per second (1 Hz) to tick Pomodoro, clock, and transient animations.
    pub fn tick_1hz(&mut self) {
        // Advance clock 1 second
        self.clock.second += 1;
        if self.clock.second >= 60 {
            self.clock.second = 0;
            self.clock.minute += 1;
            if self.clock.minute >= 60 {
                self.clock.minute = 0;
                self.clock.hour = (self.clock.hour + 1) % 24;
            }
        }

        // Tick Pomodoro
        if self.focus.running && self.focus.remaining_sec > 0 {
            self.focus.remaining_sec -= 1;
            if self.focus.remaining_sec == 0 {
                self.focus.running = false;
                self.focus.finished = true;
                if self.focus.mode == FocusMode::Work {
                    self.focus.completed_sessions = self.focus.completed_sessions.saturating_add(1);
                }
            }
        }

        // Decay transient UI highlights
        if let Some((k, t)) = self.deck_last_key {
            self.deck_last_key = if t > 1 { Some((k, t - 1)) } else { None };
        }
        if let Some((d, t)) = self.deck_last_knob {
            self.deck_last_knob = if t > 1 { Some((d, t - 1)) } else { None };
        }
        if let Some((msg, t)) = self.toast.take() {
            if t > 1 {
                self.toast = Some((msg, t - 1));
            }
        }
    }

    /// Unified hardware-aligned bottom bar labels `[K1, K2, K3]`.
    pub fn footer_labels(&self) -> [&str; 3] {
        match self.page {
            PageId::Desk => ["SYNC", "FOCUS", "DIM"],
            PageId::Host => ["OK", "NEXT", "CLEAR"],
            PageId::Focus => [
                "RESET",
                if self.focus.running { "PAUSE" } else { "START" },
                if self.focus.mode == FocusMode::Work { "BREAK" } else { "WORK" },
            ],
            PageId::Deck => {
                let p = self.config.active_deck();
                [
                    p.keys[0].label.as_str(),
                    p.keys[1].label.as_str(),
                    p.keys[2].label.as_str(),
                ]
            }
            PageId::Info => [
                match self.info_view {
                    InfoSubView::Weather3Day => "CITY",
                    InfoSubView::Markets => "CYCLE",
                },
                "SYNC",
                match self.info_view {
                    InfoSubView::Weather3Day => "MKTS",
                    InfoSubView::Markets => "3-DAY",
                },
            ],
            PageId::Sys => ["DEC", "SET", "SLEEP"],
        }
    }

    /// Process any physical input event cleanly with zero conflicts across all 6 pages.
    pub fn handle_event(&mut self, ev: InputEvent) -> Vec<AppEffect> {
        let mut effects = Vec::new();

        // Any input wakes sleeping screen first without executing accidental page action.
        if self.screen_asleep {
            self.screen_asleep = false;
            effects.push(AppEffect::SetBacklight(self.backlight_pct));
            return effects;
        }

        // Global ironclad EC11 rules:
        match ev {
            InputEvent::EncShortPress => {
                let pages = self.enabled_pages();
                let pos = pages.iter().position(|&p| p == self.page).unwrap_or(0);
                self.page = pages[(pos + 1) % pages.len()];
                return effects;
            }
            InputEvent::EncLongPress => {
                self.screen_asleep = true;
                effects.push(AppEffect::SetBacklight(0));
                return effects;
            }
            _ => {}
        }

        // Page-specific actions:
        match self.page {
            PageId::Desk => match ev {
                InputEvent::EncRotate(delta) => {
                    let n = self.config.cities.len();
                    if n > 0 {
                        let cur = self.config.active_city_idx as isize;
                        let next = (cur + delta as isize).rem_euclid(n as isize) as usize;
                        self.config.active_city_idx = next;
                        let city_name = self.config.active_city().name.clone();
                        self.set_toast(format!("CITY: {city_name}"));
                    }
                }
                InputEvent::K1Press => {
                    effects.push(AppEffect::SyncWeather(self.config.active_city_idx));
                    self.set_toast("SYNC WEATHER...");
                }
                InputEvent::K2Press => {
                    if self.config.visible_pages.focus {
                        self.page = PageId::Focus;
                    }
                }
                InputEvent::K3Press => {
                    self.backlight_pct = match self.backlight_pct {
                        0..=35 => 70,
                        36..=80 => 100,
                        _ => 30,
                    };
                    effects.push(AppEffect::SetBacklight(self.backlight_pct));
                    self.set_toast(format!("DIM {}%", self.backlight_pct));
                }
                _ => {}
            },

            PageId::Host => match ev {
                InputEvent::EncRotate(delta) => {
                    let n = self.notifications.len();
                    if n > 0 {
                        let cur = self.active_notif_idx as isize;
                        self.active_notif_idx = (cur + delta as isize).rem_euclid(n as isize) as usize;
                    }
                }
                InputEvent::K1Press => {
                    if let Some(n) = self.active_notification() {
                        effects.push(AppEffect::SendHostFeedback {
                            action: "approve".into(),
                            title: n.title.clone(),
                        });
                        self.set_toast("SENT: OK");
                    }
                }
                InputEvent::K2Press => {
                    if !self.notifications.is_empty() {
                        self.active_notif_idx = (self.active_notif_idx + 1) % self.notifications.len();
                    }
                }
                InputEvent::K3Press => {
                    if !self.notifications.is_empty() {
                        let idx = self.active_notif_idx.min(self.notifications.len() - 1);
                        self.notifications.remove(idx);
                        if self.active_notif_idx >= self.notifications.len() && self.active_notif_idx > 0 {
                            self.active_notif_idx -= 1;
                        }
                        self.set_toast("CLEARED");
                    }
                }
                _ => {}
            },

            PageId::Focus => match ev {
                InputEvent::EncRotate(delta) => {
                    if !self.focus.running {
                        let cur_min = (self.focus.total_sec / 60) as i32;
                        let next_min = (cur_min + (delta as i32) * 5).clamp(5, 90) as u32;
                        self.focus.total_sec = next_min * 60;
                        self.focus.remaining_sec = next_min * 60;
                        self.focus.finished = false;
                        if self.focus.mode == FocusMode::Work {
                            self.config.focus_work_min = next_min as u16;
                        }
                    }
                }
                InputEvent::K1Press => {
                    let mins = match self.focus.mode {
                        FocusMode::Work => self.config.focus_work_min,
                        FocusMode::Break => self.config.focus_break_min,
                    };
                    self.focus.running = false;
                    self.focus.finished = false;
                    self.focus.total_sec = (mins as u32) * 60;
                    self.focus.remaining_sec = self.focus.total_sec;
                    self.set_toast("RESET");
                }
                InputEvent::K2Press => {
                    if self.focus.finished || self.focus.remaining_sec == 0 {
                        self.focus.remaining_sec = self.focus.total_sec;
                        self.focus.finished = false;
                    }
                    self.focus.running = !self.focus.running;
                }
                InputEvent::K3Press => {
                    self.focus.mode = match self.focus.mode {
                        FocusMode::Work => FocusMode::Break,
                        FocusMode::Break => FocusMode::Work,
                    };
                    let mins = match self.focus.mode {
                        FocusMode::Work => self.config.focus_work_min,
                        FocusMode::Break => self.config.focus_break_min,
                    };
                    self.focus.running = false;
                    self.focus.finished = false;
                    self.focus.total_sec = (mins as u32) * 60;
                    self.focus.remaining_sec = self.focus.total_sec;
                }
                _ => {}
            },

            PageId::Deck => match ev {
                InputEvent::EncRotate(delta) => {
                    let mode = self.config.active_deck().knob_mode;
                    if mode != KnobHidMode::Disabled {
                        self.deck_last_knob = Some((delta, 2));
                        effects.push(AppEffect::SendHidKnob { mode, delta });
                    }
                }
                InputEvent::K1Press | InputEvent::K2Press | InputEvent::K3Press => {
                    let key_idx = match ev {
                        InputEvent::K1Press => 0,
                        InputEvent::K2Press => 1,
                        _ => 2,
                    };
                    let k = self.config.active_deck().keys[key_idx].clone();
                    self.deck_last_key = Some((key_idx, 2));
                    effects.push(AppEffect::SendHidKey {
                        action: k.action,
                        label: k.label,
                    });
                }
                InputEvent::K3LongPress => {
                    let n = self.config.deck_profiles.len();
                    if n > 1 {
                        self.config.active_deck_profile = (self.config.active_deck_profile + 1) % n;
                        let name = self.config.active_deck().name.clone();
                        self.set_toast(format!("PROF: {name}"));
                        effects.push(AppEffect::SaveConfig);
                    }
                }
                _ => {}
            },

            PageId::Info => match ev {
                InputEvent::EncRotate(_) | InputEvent::K3Press => {
                    self.info_view = match self.info_view {
                        InfoSubView::Weather3Day => InfoSubView::Markets,
                        InfoSubView::Markets => InfoSubView::Weather3Day,
                    };
                }
                InputEvent::K1Press => match self.info_view {
                    InfoSubView::Weather3Day => {
                        let n = self.config.cities.len();
                        if n > 0 {
                            self.config.active_city_idx = (self.config.active_city_idx + 1) % n;
                            let name = self.config.active_city().name.clone();
                            self.set_toast(format!("CITY: {name}"));
                        }
                    }
                    InfoSubView::Markets => {
                        if self.markets.len() > 1 {
                            self.markets.rotate_left(1);
                            let top = self.markets[0].symbol.clone();
                            self.set_toast(format!("TOP: {top}"));
                        }
                    }
                },
                InputEvent::K2Press => match self.info_view {
                    InfoSubView::Weather3Day => {
                        effects.push(AppEffect::SyncWeather(self.config.active_city_idx));
                        self.set_toast("SYNC 3-DAY...");
                    }
                    InfoSubView::Markets => {
                        effects.push(AppEffect::SyncMarkets);
                        self.set_toast("SYNC MARKETS...");
                    }
                },
                _ => {}
            },

            PageId::Sys => match ev {
                InputEvent::EncRotate(delta) => {
                    let n = SysItem::ALL.len() as isize;
                    let cur = self.sys_selected_idx as isize;
                    self.sys_selected_idx = (cur + delta as isize).rem_euclid(n) as usize;
                }
                InputEvent::K1Press | InputEvent::K2Press => {
                    let inc = matches!(ev, InputEvent::K2Press);
                    let item = SysItem::ALL[self.sys_selected_idx % SysItem::ALL.len()];
                    match item {
                        SysItem::Brightness => {
                            let cur = self.backlight_pct as i16;
                            let next = if inc { cur + 10 } else { cur - 10 }.clamp(10, 100) as u8;
                            self.backlight_pct = next;
                            if self.power.usb_present {
                                self.config.brightness_usb = next;
                            } else {
                                self.config.brightness_bat = next;
                            }
                            effects.push(AppEffect::SetBacklight(next));
                            effects.push(AppEffect::SaveConfig);
                        }
                        SysItem::RgbMode => {
                            self.config.rgb_mode = self.config.rgb_mode.next();
                            effects.push(AppEffect::SaveConfig);
                        }
                        SysItem::DeckKnob => {
                            let mode = self.config.active_deck().knob_mode;
                            self.config.active_deck_mut().knob_mode =
                                if inc { mode.next() } else { mode.prev() };
                            effects.push(AppEffect::SaveConfig);
                        }
                        SysItem::AutoSleep => {
                            let cur = self.config.auto_sleep_min as i16;
                            self.config.auto_sleep_min =
                                if inc { cur + 5 } else { cur - 5 }.clamp(5, 60) as u16;
                            effects.push(AppEffect::SaveConfig);
                        }
                        SysItem::WifiStatus => {
                            self.set_toast(format!("HTTP://{}", self.wifi.ip));
                        }
                    }
                }
                InputEvent::K3Press => {
                    self.screen_asleep = true;
                    effects.push(AppEffect::SetBacklight(0));
                    effects.push(AppEffect::EnterDeepSleep);
                }
                _ => {}
            },
        }

        effects
    }

    /// Compute desired colors for the 3 top WS2812C-2020 RGB LEDs (`[left, mid, right]`).
    pub fn compute_rgb(&self, now_ms: u64) -> [[u8; 3]; 3] {
        if self.screen_asleep || self.config.rgb_mode == RgbUserMode::Off {
            return [[0, 0, 0]; 3];
        }
        if self.config.rgb_mode == RgbUserMode::Solid {
            return [self.config.rgb_solid; 3];
        }

        // Smooth triangle wave breathing factor 0.35..=1.0
        let phase = ((now_ms % 3200) as f32) / 3200.0;
        let tri = if phase < 0.5 { phase * 2.0 } else { (1.0 - phase) * 2.0 };
        let scale = |c: [u8; 3], k: f32| -> [u8; 3] {
            [
                (c[0] as f32 * k) as u8,
                (c[1] as f32 * k) as u8,
                (c[2] as f32 * k) as u8,
            ]
        };

        match self.page {
            PageId::Desk => {
                // Soft thermal comfort ambient glow
                let base = match self.indoor.comfort_tag() {
                    "IDEAL" => [0x22, 0xC5, 0x5E],
                    "WARM" => [0xFF, 0x5A, 0x1F],
                    "HUMID" => [0x38, 0xBD, 0xF8],
                    _ => [0xF5, 0x9E, 0x0B],
                };
                let k = 0.25 + 0.35 * tri;
                [scale(base, k); 3]
            }
            PageId::Host => {
                if self.notifications.len() >= 2 {
                    // Multi-agent radar: LED 0, 1, 2 map 1:1 to top 3 concurrent agents!
                    let fast_phase = ((now_ms % 1000) as f32) / 1000.0;
                    let fast_tri = if fast_phase < 0.5 {
                        fast_phase * 2.0
                    } else {
                        (1.0 - fast_phase) * 2.0
                    };
                    let mut leds = [[0u8; 3]; 3];
                    for (slot, led) in leds.iter_mut().enumerate() {
                        if let Some(n) = self.notifications.get(slot) {
                            let base = n.rgb.unwrap_or_else(|| n.level.default_rgb());
                            let k = match n.level {
                                NotifyLevel::Error => 0.25 + 0.75 * fast_tri,
                                NotifyLevel::Waiting => 0.30 + 0.70 * tri,
                                NotifyLevel::Running => 0.40 + 0.55 * tri,
                                NotifyLevel::Success => 0.70,
                                NotifyLevel::Info => 0.50,
                            };
                            *led = scale(base, k);
                        }
                    }
                    leds
                } else {
                    let base = self
                        .active_notification()
                        .and_then(|n| n.rgb.or(Some(n.level.default_rgb())))
                        .unwrap_or([0x38, 0xBD, 0xF8]);
                    let k = 0.35 + 0.65 * tri;
                    [scale(base, k); 3]
                }
            }
            PageId::Focus => {
                if self.focus.finished {
                    let k = 0.20 + 0.80 * tri;
                    [scale([0x22, 0xC5, 0x5E], k); 3]
                } else if self.focus.mode == FocusMode::Break {
                    [scale([0x22, 0xC5, 0x5E], 0.55); 3]
                } else if self.focus.running && self.focus.remaining_sec <= 60 {
                    // Last-minute silent amber pulse
                    let k = 0.25 + 0.75 * tri;
                    [scale([0xF5, 0x9E, 0x0B], k); 3]
                } else if self.focus.running {
                    // Progressively light 1 -> 2 -> 3 LEDs in Braun Cyan
                    let p = self.focus.progress_pct();
                    let active = [0x38, 0xBD, 0xF8];
                    let dim = [0x0C, 0x24, 0x36];
                    [
                        active,
                        if p >= 33 { active } else { dim },
                        if p >= 66 { active } else { dim },
                    ]
                } else {
                    [scale([0xFF, 0x5A, 0x1F], 0.35); 3]
                }
            }
            PageId::Deck => {
                let mut leds = [[0x18, 0x1C, 0x24]; 3];
                if let Some((idx, _)) = self.deck_last_key {
                    leds[idx.min(2)] = [0xFF, 0x5A, 0x1F];
                } else if self.deck_last_knob.is_some() {
                    leds = [[0x38, 0xBD, 0xF8]; 3];
                } else {
                    leds = [scale([0xFF, 0x5A, 0x1F], 0.25); 3];
                }
                leds
            }
            PageId::Info => match self.info_view {
                InfoSubView::Weather3Day => [scale([0x38, 0xBD, 0xF8], 0.45); 3],
                InfoSubView::Markets => {
                    let up = self.markets.first().map(|m| m.change_pct >= 0.0).unwrap_or(true);
                    let base = if up { [0x22, 0xC5, 0x5E] } else { [0xEF, 0x44, 0x44] };
                    [scale(base, 0.45); 3]
                }
            },
            PageId::Sys => [[0x20, 0x26, 0x30]; 3],
        }
    }
}

fn default_placeholder_quote(symbol: &str) -> MarketQuote {
    match symbol {
        "HKD/CNY" => MarketQuote {
            symbol: symbol.into(),
            name: "FX SPOT".into(),
            price: 0.9312,
            decimals: 4,
            change_pct: 0.05,
            sparkline: [0.930, 0.930, 0.931, 0.930, 0.931, 0.931, 0.931, 0.931, 0.931, 0.931, 0.931, 0.9312],
            cached: true,
        },
        "EUR/USD" => MarketQuote {
            symbol: symbol.into(),
            name: "FX SPOT".into(),
            price: 1.0542,
            decimals: 4,
            change_pct: -0.18,
            sparkline: [1.058, 1.057, 1.057, 1.056, 1.056, 1.055, 1.056, 1.055, 1.055, 1.054, 1.054, 1.0542],
            cached: true,
        },
        "JPY/CNY" => MarketQuote {
            symbol: symbol.into(),
            name: "100 JPY".into(),
            price: 4.812,
            decimals: 3,
            change_pct: 0.31,
            sparkline: [4.79, 4.79, 4.80, 4.79, 4.80, 4.80, 4.81, 4.80, 4.81, 4.81, 4.81, 4.812],
            cached: true,
        },
        "ETH/USD" => MarketQuote {
            symbol: symbol.into(),
            name: "CRYPTO".into(),
            price: 3640.0,
            decimals: 0,
            change_pct: 2.15,
            sparkline: [3510.0, 3530.0, 3520.0, 3560.0, 3580.0, 3575.0, 3590.0, 3605.0, 3610.0, 3625.0, 3630.0, 3640.0],
            cached: true,
        },
        "NDX" => MarketQuote {
            symbol: symbol.into(),
            name: "NASDAQ".into(),
            price: 20930.5,
            decimals: 1,
            change_pct: 0.64,
            sparkline: [20760.0, 20790.0, 20810.0, 20800.0, 20830.0, 20845.0, 20860.0, 20875.0, 20890.0, 20900.0, 20915.0, 20930.5],
            cached: true,
        },
        "SPX" => MarketQuote {
            symbol: symbol.into(),
            name: "S&P 500".into(),
            price: 6032.4,
            decimals: 1,
            change_pct: 0.42,
            sparkline: [5995.0, 6001.0, 6005.0, 6003.0, 6010.0, 6012.0, 6018.0, 6020.0, 6022.0, 6025.0, 6029.0, 6032.4],
            cached: true,
        },
        _ => MarketQuote {
            symbol: symbol.into(),
            name: "WATCH".into(),
            price: 100.00,
            decimals: 2,
            change_pct: 0.00,
            sparkline: [100.0; 12],
            cached: true,
        },
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_default_preset_cities_are_sz_zp_xm() {
        let app = DeskPodApp::demo_populated();
        let names: Vec<&str> = app.config.cities.iter().map(|c| c.name.as_str()).collect();
        assert_eq!(names, vec!["SHENZHEN", "ZHANGPU", "XIAMEN"]);
    }

    #[test]
    fn test_ec11_short_press_cycles_pages_and_respects_visibility() {
        let mut app = DeskPodApp::demo_populated();
        app.config.visible_pages.deck = false;
        assert_eq!(app.page, PageId::Desk);
        app.handle_event(InputEvent::EncShortPress);
        assert_eq!(app.page, PageId::Host);
        app.handle_event(InputEvent::EncShortPress);
        assert_eq!(app.page, PageId::Focus);
        app.handle_event(InputEvent::EncShortPress);
        assert_eq!(app.page, PageId::Info); // Skipped hidden DECK!
        app.handle_event(InputEvent::EncShortPress);
        assert_eq!(app.page, PageId::Sys);
        app.handle_event(InputEvent::EncShortPress);
        assert_eq!(app.page, PageId::Desk);
    }

    #[test]
    fn test_desk_knob_switches_cities_wraparound() {
        let mut app = DeskPodApp::demo_populated();
        assert_eq!(app.config.active_city().name, "SHENZHEN");
        app.handle_event(InputEvent::EncRotate(1));
        assert_eq!(app.config.active_city().name, "ZHANGPU");
        app.handle_event(InputEvent::EncRotate(1));
        assert_eq!(app.config.active_city().name, "XIAMEN");
        app.handle_event(InputEvent::EncRotate(1));
        assert_eq!(app.config.active_city().name, "SHENZHEN");
        app.handle_event(InputEvent::EncRotate(-1));
        assert_eq!(app.config.active_city().name, "XIAMEN");
    }

    #[test]
    fn test_focus_timer_and_completion() {
        let mut app = DeskPodApp::demo_populated();
        app.page = PageId::Focus;
        app.focus = FocusState::new(1);
        app.focus.remaining_sec = 2;
        app.focus.running = true;
        app.tick_1hz();
        assert_eq!(app.focus.remaining_sec, 1);
        assert!(app.focus.running);
        app.tick_1hz();
        assert_eq!(app.focus.remaining_sec, 0);
        assert!(!app.focus.running);
        assert!(app.focus.finished);
        assert_eq!(app.focus.completed_sessions, 1);
    }

    #[test]
    fn test_deck_hid_effects_and_profile_switch() {
        let mut app = DeskPodApp::demo_populated();
        app.page = PageId::Deck;
        let eff = app.handle_event(InputEvent::EncRotate(1));
        assert_eq!(
            eff,
            vec![AppEffect::SendHidKnob {
                mode: KnobHidMode::Volume,
                delta: 1
            }]
        );
        app.handle_event(InputEvent::K3LongPress);
        assert_eq!(app.config.active_deck().name, "MEETING");
    }

    #[test]
    fn test_long_press_sleep_and_wake() {
        let mut app = DeskPodApp::demo_populated();
        let eff = app.handle_event(InputEvent::EncLongPress);
        assert!(app.screen_asleep);
        assert_eq!(eff, vec![AppEffect::SetBacklight(0)]);
        assert_eq!(app.compute_rgb(0), [[0, 0, 0]; 3]);

        // Next press wakes screen without changing page
        let eff2 = app.handle_event(InputEvent::K1Press);
        assert!(!app.screen_asleep);
        assert_eq!(app.page, PageId::Desk);
        assert_eq!(eff2, vec![AppEffect::SetBacklight(app.backlight_pct)]);
    }

    #[test]
    fn test_push_notification_jumps_to_host_page() {
        let mut app = DeskPodApp::demo_populated();
        app.notifications.clear();
        app.page = PageId::Desk;
        app.push_notification(HostNotification {
            id: Some("ci:main".into()),
            title: "CI PASS".into(),
            msg: "Firmware green".into(),
            progress: Some(100),
            level: NotifyLevel::Success,
            rgb: None,
            time_label: "18:00".into(),
        });
        assert_eq!(app.page, PageId::Host);
        assert_eq!(app.active_notification().unwrap().title, "CI PASS");
    }

    #[test]
    fn test_multi_agent_upsert_priority_and_per_led_radar() {
        let mut app = DeskPodApp::demo_populated();
        app.notifications.clear();
        app.page = PageId::Host;

        app.push_notification(HostNotification {
            id: Some("codex:web".into()),
            title: "CODEX".into(),
            msg: "Done".into(),
            progress: Some(100),
            level: NotifyLevel::Success,
            rgb: None,
            time_label: "18:00".into(),
        });
        app.push_notification(HostNotification {
            id: Some("agy:deskpod".into()),
            title: "AGY".into(),
            msg: "Running 30%".into(),
            progress: Some(30),
            level: NotifyLevel::Running,
            rgb: None,
            time_label: "18:01".into(),
        });
        // Upsert agy:deskpod in place -> still only 2 cards!
        app.push_notification(HostNotification {
            id: Some("agy:deskpod".into()),
            title: "AGY".into(),
            msg: "Waiting approval".into(),
            progress: Some(80),
            level: NotifyLevel::Waiting,
            rgb: None,
            time_label: "18:02".into(),
        });
        app.push_notification(HostNotification {
            id: Some("claude:api".into()),
            title: "CLAUDE".into(),
            msg: "Build failed".into(),
            progress: None,
            level: NotifyLevel::Error,
            rgb: None,
            time_label: "18:03".into(),
        });

        assert_eq!(app.notifications.len(), 3);
        // Priority order: ERR > WAIT > DONE
        assert_eq!(app.notifications[0].id.as_deref(), Some("claude:api"));
        assert_eq!(app.notifications[1].id.as_deref(), Some("agy:deskpod"));
        assert_eq!(app.notifications[2].id.as_deref(), Some("codex:web"));

        // 3 LEDs show distinct colors (Red > Amber > Green)
        let leds = app.compute_rgb(500);
        assert!(leds[0][0] > leds[0][1] && leds[0][0] > leds[0][2]); // Red
        assert!(leds[1][0] > leds[1][2] && leds[1][1] > leds[1][2]); // Amber
        assert!(leds[2][1] > leds[2][0] && leds[2][1] > leds[2][2]); // Green
    }

    #[test]
    fn test_apply_config_preserves_password_and_updates_markets_and_focus() {
        let mut app = DeskPodApp::demo_populated();
        app.config.wifi_pass = "secret123".into();
        app.focus.running = false;

        let mut updated = app.config.redacted();
        assert!(updated.wifi_pass.is_empty());
        updated.focus_work_min = 45;
        updated.market_symbols = vec!["USD/CNY".into(), "ETH/USD".into(), "NDX".into()];
        app.apply_config(updated);

        assert_eq!(app.config.wifi_pass, "secret123");
        assert_eq!(app.focus.total_sec, 45 * 60);
        let syms: Vec<&str> = app.markets.iter().map(|m| m.symbol.as_str()).collect();
        assert_eq!(syms, vec!["USD/CNY", "ETH/USD", "NDX"]);
    }
}
