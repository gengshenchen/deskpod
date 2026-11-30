//! Dual-mode Wi-Fi controller:
//!  1. Attempts STA connection if `wifi_ssid` is saved in NVS.
//!  2. On first boot or connection failure, opens SoftAP `DeskPod-Setup` (192.168.4.1)
//!     with Captive Portal DNS so mobile/laptop opens the web config automatically.
//!  3. Starts SNTP clock sync when STA connects.

use std::sync::atomic::AtomicBool;
use std::sync::Arc;

use anyhow::Result;
use deskpod_core::model::WifiState;
use deskpod_core::DeskPodConfig;
use esp_idf_svc::eventloop::EspSystemEventLoop;
use esp_idf_svc::hal::modem::Modem;
use esp_idf_svc::nvs::EspDefaultNvsPartition;
use esp_idf_svc::sntp::EspSntp;
use esp_idf_svc::wifi::{
    AccessPointConfiguration, AuthMethod, BlockingWifi, ClientConfiguration, Configuration,
    EspWifi,
};
use log::{info, warn};

use crate::net::captive_dns::spawn_captive_dns;

#[allow(dead_code)]
pub struct WifiHandle<'d> {
    pub wifi: BlockingWifi<EspWifi<'d>>,
    pub sntp: Option<EspSntp<'static>>,
    pub state: WifiState,
    pub dns_running: Arc<AtomicBool>,
}

impl<'d> WifiHandle<'d> {
    pub fn start(
        modem: Modem<'d>,
        sysloop: EspSystemEventLoop,
        nvs: EspDefaultNvsPartition,
        cfg: &DeskPodConfig,
    ) -> Result<Self> {
        let esp_wifi = EspWifi::new(modem, sysloop.clone(), Some(nvs))?;
        let mut wifi = BlockingWifi::wrap(esp_wifi, sysloop)?;
        let dns_running = Arc::new(AtomicBool::new(false));

        if !cfg.wifi_ssid.trim().is_empty() {
            info!("[WIFI] Attempting STA connect to '{}'...", cfg.wifi_ssid);
            let sta_cfg = ClientConfiguration {
                ssid: cfg.wifi_ssid.as_str().try_into().unwrap_or_default(),
                password: cfg.wifi_pass.as_str().try_into().unwrap_or_default(),
                auth_method: if cfg.wifi_pass.is_empty() {
                    AuthMethod::None
                } else {
                    AuthMethod::WPA2Personal
                },
                ..Default::default()
            };
            wifi.set_configuration(&Configuration::Client(sta_cfg))?;
            wifi.start()?;

            if wifi.connect().is_ok() && wifi.wait_netif_up().is_ok() {
                let ip_info = wifi.wifi().sta_netif().get_ip_info()?;
                let ip_str = ip_info.ip.to_string();
                info!("[WIFI] STA connected! IP = {ip_str} (http://{}.local/)", cfg.hostname);
                let sntp = match EspSntp::new_default() {
                    Ok(s) => Some(s),
                    Err(e) => {
                        warn!("[SNTP] Failed to start SNTP: {e}");
                        None
                    }
                };
                return Ok(Self {
                    wifi,
                    sntp,
                    state: WifiState {
                        connected: true,
                        ap_mode: false,
                        ssid: cfg.wifi_ssid.clone(),
                        ip: ip_str,
                        rssi_dbm: -55,
                    },
                    dns_running,
                });
            }
            warn!("[WIFI] STA connect failed; falling back to SoftAP 'DeskPod-Setup'");
            let _ = wifi.stop();
        }

        // Fallback / First-boot SoftAP Captive Portal
        let ap_cfg = AccessPointConfiguration {
            ssid: "DeskPod-Setup".try_into().unwrap_or_default(),
            auth_method: AuthMethod::None,
            max_connections: 4,
            ..Default::default()
        };
        wifi.set_configuration(&Configuration::AccessPoint(ap_cfg))?;
        wifi.start()?;
        wifi.wait_netif_up()?;

        let ap_ip_info = wifi.wifi().ap_netif().get_ip_info()?;
        let octets = ap_ip_info.ip.octets();
        dns_running.store(true, std::sync::atomic::Ordering::Relaxed);
        spawn_captive_dns(octets, Arc::clone(&dns_running));

        info!("[WIFI] SoftAP 'DeskPod-Setup' ready at http://{}/", ap_ip_info.ip);
        Ok(Self {
            wifi,
            sntp: None,
            state: WifiState {
                connected: false,
                ap_mode: true,
                ssid: "DeskPod-Setup".into(),
                ip: ap_ip_info.ip.to_string(),
                rssi_dbm: 0,
            },
            dns_running,
        })
    }
}
