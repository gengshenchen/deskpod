//! Minimal UDP Port 53 Captive Portal DNS responder for SoftAP `DeskPod-Setup`.
//! Answers every A-record query with `192.168.4.1` so phones auto-pop the setup page.

use std::net::UdpSocket;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::thread;
use std::time::Duration;

use log::{info, warn};

pub fn spawn_captive_dns(ap_ip: [u8; 4], running: Arc<AtomicBool>) {
    thread::Builder::new()
        .name("captive_dns".into())
        .stack_size(4096)
        .spawn(move || {
            let sock = match UdpSocket::bind("0.0.0.0:53") {
                Ok(s) => s,
                Err(e) => {
                    warn!("[DNS] Bind :53 failed: {e}");
                    return;
                }
            };
            let _ = sock.set_read_timeout(Some(Duration::from_millis(500)));
            info!("[DNS] Captive Portal DNS active -> {}.{}.{}.{}", ap_ip[0], ap_ip[1], ap_ip[2], ap_ip[3]);

            let mut req = [0u8; 512];
            while running.load(Ordering::Relaxed) {
                let (n, peer) = match sock.recv_from(&mut req) {
                    Ok(v) => v,
                    Err(_) => continue,
                };
                if n < 12 || n + 16 > req.len() {
                    continue;
                }
                let mut resp = Vec::with_capacity(n + 16);
                resp.extend_from_slice(&req[..n]);
                // QR=1 (response), AA=1, RD=copied, RA=0, RCODE=0
                resp[2] = 0x84;
                resp[3] = 0x00;
                // ANCOUNT = 1, NSCOUNT = 0, ARCOUNT = 0
                resp[6] = 0x00;
                resp[7] = 0x01;
                resp[8] = 0x00;
                resp[9] = 0x00;
                resp[10] = 0x00;
                resp[11] = 0x00;
                // Pointer to QNAME at offset 12 (0xC00C), TYPE A (1), CLASS IN (1), TTL 30s, RDLEN 4, IPv4
                resp.extend_from_slice(&[
                    0xC0, 0x0C,
                    0x00, 0x01,
                    0x00, 0x01,
                    0x00, 0x00, 0x00, 0x1E,
                    0x00, 0x04,
                    ap_ip[0], ap_ip[1], ap_ip[2], ap_ip[3],
                ]);
                let _ = sock.send_to(&resp, peer);
            }
        })
        .ok();
}
