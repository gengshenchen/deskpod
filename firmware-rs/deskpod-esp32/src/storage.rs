//! Persistent JSON configuration stored in ESP32-S3 NVS Flash (`deskpod` namespace).

use anyhow::Result;
use deskpod_core::DeskPodConfig;
use esp_idf_svc::nvs::{EspDefaultNvsPartition, EspNvs, NvsDefault};
use log::{info, warn};

const NS: &str = "deskpod";
const KEY_CFG: &str = "cfg_json";

pub struct ConfigStore {
    nvs: EspNvs<NvsDefault>,
}

impl ConfigStore {
    pub fn open(partition: EspDefaultNvsPartition) -> Result<Self> {
        let nvs = EspNvs::new(partition, NS, true)?;
        Ok(Self { nvs })
    }

    pub fn load(&self) -> DeskPodConfig {
        let mut buf = [0u8; 4096];
        match self.nvs.get_str(KEY_CFG, &mut buf) {
            Ok(Some(json)) => match serde_json::from_str::<DeskPodConfig>(json) {
                Ok(mut cfg) => {
                    cfg.sanitize();
                    info!("[NVS] Loaded DeskPodConfig ({} bytes, {} cities)", json.len(), cfg.cities.len());
                    cfg
                }
                Err(e) => {
                    warn!("[NVS] Corrupt config JSON ({e}), using defaults");
                    DeskPodConfig::default()
                }
            },
            Ok(None) => {
                info!("[NVS] First boot — initializing default config (Shenzhen/Zhangpu/Xiamen)");
                DeskPodConfig::default()
            }
            Err(e) => {
                warn!("[NVS] Read error ({e}), using defaults");
                DeskPodConfig::default()
            }
        }
    }

    pub fn save(&mut self, cfg: &DeskPodConfig) -> Result<()> {
        let json = serde_json::to_string(cfg)?;
        self.nvs.set_str(KEY_CFG, &json)?;
        info!("[NVS] Saved DeskPodConfig ({} bytes)", json.len());
        Ok(())
    }
}
