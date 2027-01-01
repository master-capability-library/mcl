// The only command of the window is declared here, so that a window without its permission cannot call it. The list of questions that the
// host lets through is read from the contract of the bridge when the program is built.
use std::{env, fs, path::Path};

fn questions() -> String {
    let folder = Path::new("../bridge/contract");
    println!("cargo:rerun-if-changed={}", folder.display());
    let mut files: Vec<_> = fs::read_dir(folder).expect("contract").map(|f| f.expect("contract").path()).filter(|p| p.extension().is_some_and(|e| e == "txt")).collect();
    files.sort();
    let mut names = Vec::new();
    for file in files {
        let area = file.file_stem().and_then(|s| s.to_str()).expect("the name of an area").to_owned();
        for line in fs::read_to_string(&file).expect("contract").lines() {
            if let Some(verb) = line.split('#').next().unwrap_or("").split_whitespace().next() {
                names.push(format!("{area}.{verb}"));
            }
        }
    }
    format!("&{names:?}")
}

fn main() {
    let out = env::var("OUT_DIR").expect("OUT_DIR");
    fs::write(Path::new(&out).join("questions.rs"), questions()).expect("questions.rs");
    println!("cargo:rerun-if-env-changed=MCL_PYTHON");
    let commands = tauri_build::AppManifest::new().commands(&["ask"]);
    let windows = tauri_build::WindowsAttributes::new().window_icon_path("../../build/desktop/icon.ico");
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(commands).windows_attributes(windows)).expect("tauri-build");
    let _ = fs::remove_dir_all("gen"); // schemas for an editor of code: this repository keeps no JSON and no generated file
}
