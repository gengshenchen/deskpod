//! Live HTTPS fetchers (Open-Meteo 3-day weather + free FX/Crypto market quotes)
//! running asynchronously on a dedicated background worker thread so UI stays 60fps responsive.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::Receiver;
use std::sync::{Arc, Mutex};
use std::thread;

use anyhow::{anyhow, Result};
use deskpod_core::{CityConfig, CityWeather, DayForecast, DeskPodApp, MarketQuote, WeatherKind};
use embedded_svc::http::client::Client as HttpClient;
use esp_idf_svc::http::client::{Configuration as HttpClientCfg, EspHttpConnection};
use log::{info, warn};
use serde::Deserialize;

pub enum FetchJob {
    WeatherCity(usize),
    AllCities,
    Markets,
}

pub fn spawn_fetch_worker(
    rx: Receiver<FetchJob>,
    app: Arc<Mutex<DeskPodApp>>,
    dirty_flag: Arc<AtomicBool>,
) {
    thread::Builder::new()
        .name("net_fetch".into())
        .stack_size(12288)
        .spawn(move || {
            for job in rx {
                let wifi_ok = app.lock().unwrap().wifi.connected;
                if !wifi_ok {
                    continue;
                }
                match job {
                    FetchJob::WeatherCity(idx) => {
                        let city_opt = app.lock().unwrap().config.cities.get(idx).cloned();
                        if let Some(city) = city_opt {
                            match fetch_open_meteo(&city) {
                                Ok(w) => {
                                    let mut g = app.lock().unwrap();
                                    if let Some(slot) = g.weather_by_city.get_mut(idx) {
                                        *slot = w;
                                        dirty_flag.store(true, Ordering::Relaxed);
                                    }
                                }
                                Err(e) => warn!("[NET] Weather fetch '{}' failed: {e}", city.name),
                            }
                        }
                    }
                    FetchJob::AllCities => {
                        let cities = app.lock().unwrap().config.cities.clone();
                        for (idx, city) in cities.iter().enumerate() {
                            if let Ok(w) = fetch_open_meteo(city) {
                                let mut g = app.lock().unwrap();
                                if let Some(slot) = g.weather_by_city.get_mut(idx) {
                                    *slot = w;
                                    dirty_flag.store(true, Ordering::Relaxed);
                                }
                            }
                        }
                    }
                    FetchJob::Markets => {
                        let symbols = app.lock().unwrap().config.market_symbols.clone();
                        if let Ok(quotes) = fetch_markets(&symbols) {
                            let mut g = app.lock().unwrap();
                            g.markets = quotes;
                            dirty_flag.store(true, Ordering::Relaxed);
                        }
                    }
                }
            }
        })
        .ok();
}

fn https_get_string(url: &str) -> Result<String> {
    let conn = EspHttpConnection::new(&HttpClientCfg {
        crt_bundle_attach: Some(esp_idf_svc::sys::esp_crt_bundle_attach),
        timeout: Some(std::time::Duration::from_secs(10)),
        ..Default::default()
    })?;
    let mut client = HttpClient::wrap(conn);
    let req = client.get(url)?;
    let mut resp = req.submit()?;
    let status = resp.status();
    if !(200..300).contains(&status) {
        return Err(anyhow!("HTTP {status}"));
    }
    let mut body = Vec::with_capacity(4096);
    let mut chunk = [0u8; 1024];
    loop {
        let n = resp.read(&mut chunk)?;
        if n == 0 {
            break;
        }
        body.extend_from_slice(&chunk[..n]);
        if body.len() > 24 * 1024 {
            break;
        }
    }
    Ok(String::from_utf8_lossy(&body).into_owned())
}

#[derive(Deserialize)]
struct OpenMeteoResp {
    current: OmCurrent,
    daily: OmDaily,
}

#[derive(Deserialize)]
struct OmCurrent {
    temperature_2m: f64,
    relative_humidity_2m: f64,
    apparent_temperature: f64,
    weather_code: u8,
    wind_speed_10m: f64,
}

#[derive(Deserialize)]
struct OmDaily {
    time: Vec<String>,
    weather_code: Vec<u8>,
    temperature_2m_max: Vec<f64>,
    temperature_2m_min: Vec<f64>,
    precipitation_probability_max: Vec<u8>,
}

fn fetch_open_meteo(city: &CityConfig) -> Result<CityWeather> {
    let url = format!(
        "https://api.open-meteo.com/v1/forecast?latitude={:.4}&longitude={:.4}&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=auto&forecast_days=3",
        city.lat, city.lon
    );
    let text = https_get_string(&url)?;
    let om: OpenMeteoResp = serde_json::from_str(&text)?;

    let mk_day = |i: usize| -> DayForecast {
        let label = om
            .daily
            .time
            .get(i)
            .and_then(|s| s.get(5..10))
            .unwrap_or("DAY")
            .to_string();
        DayForecast {
            day_label: label,
            kind: WeatherKind::from_wmo(*om.daily.weather_code.get(i).unwrap_or(&0)),
            temp_max_c: *om.daily.temperature_2m_max.get(i).unwrap_or(&0.0) as f32,
            temp_min_c: *om.daily.temperature_2m_min.get(i).unwrap_or(&0.0) as f32,
            pop_pct: *om.daily.precipitation_probability_max.get(i).unwrap_or(&0),
        }
    };

    info!("[NET] Open-Meteo '{}' = {:.1}C", city.name, om.current.temperature_2m);
    Ok(CityWeather {
        city_name: city.name.clone(),
        temp_c: om.current.temperature_2m as f32,
        feels_like_c: om.current.apparent_temperature as f32,
        humidity_pct: om.current.relative_humidity_2m.round() as u8,
        wind_kmh: om.current.wind_speed_10m as f32,
        kind: WeatherKind::from_wmo(om.current.weather_code),
        daily: [mk_day(0), mk_day(1), mk_day(2)],
        updated_label: "LIVE".into(),
        valid: true,
    })
}

#[derive(Deserialize)]
struct ErApiResp {
    rates: std::collections::HashMap<String, f64>,
}

#[derive(Deserialize)]
struct CoinbaseResp {
    data: CoinbaseData,
}

#[derive(Deserialize)]
struct CoinbaseData {
    amount: String,
}

fn fetch_markets(symbols: &[String]) -> Result<Vec<MarketQuote>> {
    let fx_rates = https_get_string("https://open.er-api.com/v6/latest/USD")
        .ok()
        .and_then(|s| serde_json::from_str::<ErApiResp>(&s).ok())
        .map(|r| r.rates);

    let mut out = Vec::new();
    for sym in symbols.iter().take(3) {
        let q = match sym.as_str() {
            "USD/CNY" => {
                let p = fx_rates.as_ref().and_then(|m| m.get("CNY").copied()).unwrap_or(7.24);
                mk_quote("USD/CNY", "FX SPOT", p, 4, 0.0, false)
            }
            "HKD/CNY" => {
                let cny = fx_rates.as_ref().and_then(|m| m.get("CNY").copied()).unwrap_or(7.24);
                let hkd = fx_rates.as_ref().and_then(|m| m.get("HKD").copied()).unwrap_or(7.78);
                mk_quote("HKD/CNY", "FX SPOT", cny / hkd, 4, 0.0, false)
            }
            "EUR/USD" => {
                let eur = fx_rates.as_ref().and_then(|m| m.get("EUR").copied()).unwrap_or(0.95);
                mk_quote("EUR/USD", "FX SPOT", 1.0 / eur, 4, 0.0, false)
            }
            "JPY/CNY" => {
                let cny = fx_rates.as_ref().and_then(|m| m.get("CNY").copied()).unwrap_or(7.24);
                let jpy = fx_rates.as_ref().and_then(|m| m.get("JPY").copied()).unwrap_or(150.0);
                mk_quote("JPY/CNY", "100 JPY", (cny / jpy) * 100.0, 3, 0.0, false)
            }
            "BTC/USD" => {
                let p = fetch_coinbase_spot("BTC-USD").unwrap_or(96000.0);
                mk_quote("BTC/USD", "CRYPTO", p, 0, 0.0, false)
            }
            "ETH/USD" => {
                let p = fetch_coinbase_spot("ETH-USD").unwrap_or(3600.0);
                mk_quote("ETH/USD", "CRYPTO", p, 0, 0.0, false)
            }
            other => mk_quote(other, "WATCH", 0.0, 2, 0.0, true),
        };
        out.push(q);
    }
    Ok(out)
}

fn fetch_coinbase_spot(pair: &str) -> Option<f64> {
    let url = format!("https://api.coinbase.com/v2/prices/{pair}/spot");
    let text = https_get_string(&url).ok()?;
    let cb: CoinbaseResp = serde_json::from_str(&text).ok()?;
    cb.data.amount.parse::<f64>().ok()
}

fn mk_quote(symbol: &str, name: &str, price: f64, decimals: u8, chg: f32, cached: bool) -> MarketQuote {
    let p = price as f32;
    MarketQuote {
        symbol: symbol.into(),
        name: name.into(),
        price,
        decimals,
        change_pct: chg,
        sparkline: [p; 12],
        cached,
    }
}
