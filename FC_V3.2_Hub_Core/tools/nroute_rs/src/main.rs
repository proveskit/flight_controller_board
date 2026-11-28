//! nroute <job folder> [--only OBJECT,... --prev result.txt]: reads job.txt and the maps, writes result.txt and
//! near_miss.json into the folder. --only lays the named objects again and keeps every other object's copper from --prev.
use nroute::io;
use std::fs;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let dir = &args[1];
    let opt = |k: &str| args.iter().position(|a| a == k).map(|p| args[p + 1].clone());
    let (mut r, settings) = io::load(dir);
    let only: Vec<usize> = match opt("--only") {
        Some(names) => names.split(',').map(|n| r.objs.iter().position(|o| o.name == n).unwrap_or_else(|| panic!("no object {}", n))).collect(),
        None => (0..r.objs.len()).collect(),
    };
    if let Some(prev) = opt("--prev") {
        io::keep(&mut r, &fs::read_to_string(prev).expect("--prev"), &only);
    }
    r.verbose = true;
    r.negotiate(&only);
    fs::write(format!("{}/result.txt", dir), io::result(&r, &settings)).unwrap();
    let path = format!("{}/near_miss.json", dir);
    let mut found: Vec<String> = Vec::new();
    fs::write(&path, "[]\n").unwrap();
    r.near_miss(&only, |row| {
        found.push(row.to_string());
        fs::write(&path, format!("[\n  {}\n]\n", found.join(",\n  "))).unwrap();
    });
    println!("negotiation {:.1} s", r.secs);
    for l in &r.log {
        println!("{}", l);
    }
}
