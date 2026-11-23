// Bakes the hash of this crate's source into the library as SRC_HASH, the sum tools/rs_lib.py makes of the same files:
// FNV-1a 64 over the name and the bytes of Cargo.toml, build.rs and every .rs file under src/ (at any depth), names sorted.
use std::{env, fs, path::Path};

fn walk(root: &Path, dir: &str, out: &mut Vec<String>) {
    for e in fs::read_dir(root.join(dir)).unwrap() {
        let e = e.unwrap();
        let name = format!("{}/{}", dir, e.file_name().to_string_lossy());
        if e.file_type().unwrap().is_dir() {
            walk(root, &name, out);
        } else if name.ends_with(".rs") {
            out.push(name);
        }
    }
}

fn main() {
    let root = env::var("CARGO_MANIFEST_DIR").unwrap();
    let root = Path::new(&root);
    let mut src: Vec<String> = Vec::new();
    walk(root, "src", &mut src);
    src.sort();
    let mut h: u64 = 0xcbf29ce484222325;
    for name in ["Cargo.toml".to_string(), "build.rs".to_string()].iter().chain(src.iter()) {
        for b in name.bytes().chain(fs::read(root.join(name)).unwrap()) {
            h = (h ^ b as u64).wrapping_mul(0x100000001b3);
        }
        println!("cargo:rerun-if-changed={}", name);
    }
    println!("cargo:rerun-if-changed=src");
    println!("cargo:rustc-env=SRC_HASH={:016x}", h);
}
