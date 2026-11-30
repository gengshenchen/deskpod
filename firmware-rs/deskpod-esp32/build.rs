use std::fs;
use std::io::Write;
use std::path::PathBuf;

use flate2::write::GzEncoder;
use flate2::Compression;

fn main() {
    // 1. Standard ESP-IDF build integration
    embuild::espidf::sysenv::output();

    // 2. Gzip-compress shared single-file web portal (../web/index.html) into OUT_DIR/index.html.gz
    let web_src = PathBuf::from("../web/index.html");
    println!("cargo:rerun-if-changed={}", web_src.display());
    let html = fs::read(&web_src).expect("Missing shared ../web/index.html");

    let mut enc = GzEncoder::new(Vec::new(), Compression::best());
    enc.write_all(&html).expect("gzip write failed");
    let gz = enc.finish().expect("gzip finish failed");

    let out_dir = PathBuf::from(std::env::var("OUT_DIR").unwrap());
    fs::write(out_dir.join("index.html.gz"), &gz).expect("Failed to write index.html.gz");
}
