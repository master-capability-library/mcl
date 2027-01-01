//! The host of the MCL window.
//!
//! It opens one window, starts one Python process with fixed words and passes questions on to it. It has no rule of MCL: it does not read the
//! library, order results or judge anything. The protocol and the list of questions are the ones of mcl_desktop/bridge/wire.py and contract/.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{BufRead, BufReader, Read, Write};
use std::os::windows::process::CommandExt;
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{channel, Receiver};
use std::sync::Mutex;
use std::time::Duration;

use serde_json::{json, Map, Value};
use tauri::webview::{NewWindowResponse, PermissionResponse};
use tauri::{Manager, RunEvent, State, WebviewUrl, WebviewWindowBuilder};

const PROTOCOL: &str = "mcl-desktop/0.2";
const QUESTIONS: &[&str] = include!(concat!(env!("OUT_DIR"), "/questions.rs"));
const REQUEST_MAX: usize = 32 * 1024;
const ANSWER_MAX: u64 = 512 * 1024 + 1;
const START: Duration = Duration::from_secs(30); // 0.4 s when the computer rests; 17.6 s was seen with every core busy. One that ends is noticed at once
const WAIT: Duration = Duration::from_secs(20);
const STARTS_MAX: u32 = 5; // a bridge that keeps falling is not started for ever
const CREATE_NO_WINDOW: u32 = 0x0800_0000;
// The page comes from inside the program. Whatever else the engine of the window wants from the network does not find an address.
// The two words about OneAuth: without them WebView2 159 loads the library of Microsoft accounts when a window that was in front closes, and
// that library connects to port 443 by itself, without the rule of addresses. Both are needed. They are names of the engine that Microsoft
// does not document: dev/window.ps1 watches the engine until it ends, and has to be run again with each version of WebView2.
const ENGINE: &str = "--disable-features=msWebOOUI,msPdfOOUI,msSmartScreenProtection,msOneAuthWAM,msForceOneAuthWAM --disable-background-networking --disable-component-update --disable-domain-reliability --disable-sync --no-pings --disable-blink-features=FileSystemAccessLocal,FileSystemAccess --host-resolver-rules=\"MAP * ~NOTFOUND\"";

fn refusal(code: &str, retryable: bool) -> Value {
    json!({ "code": code, "retryable": retryable })
}

/// Where Python and the bridge are: next to the program, or in the sources when it was built with MCL_PYTHON (an absolute path).
fn places() -> Option<(PathBuf, PathBuf)> {
    if let Some(python) = option_env!("MCL_PYTHON") {
        return Some((python.into(), concat!(env!("CARGO_MANIFEST_DIR"), "/../bridge/run.py").into()));
    }
    let here = std::env::current_exe().ok()?.parent()?.to_path_buf();
    Some((here.join("python").join("python.exe"), here.join("app").join("mcl_desktop").join("bridge").join("run.py")))
}

/// A folder that nobody has used, for what the engine of the window writes: nothing stays from one window to the next, and in a used one
/// WebView2 159 was also seen connecting while the window was open. A new folder alone does not avoid the connection of the end: see ENGINE.
/// The folders of windows that have ended are removed: Windows does not let a folder with open files change its name, so one in use stays.
fn fresh(app: &tauri::App) -> Result<PathBuf, Box<dyn std::error::Error>> {
    let all = app.path().app_local_data_dir()?.join("window");
    std::fs::create_dir_all(&all)?;
    let mine = std::process::id();
    for (n, old) in std::fs::read_dir(&all)?.flatten().enumerate() {
        let gone = all.join(format!("gone-{mine}-{n}"));
        if std::fs::rename(old.path(), &gone).is_ok() {
            let _ = std::fs::remove_dir_all(gone);
        }
    }
    let since = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)?.as_millis();
    Ok(all.join(format!("{mine}-{since}")))
}

struct Live {
    child: Child,
    ask: Option<ChildStdin>,
    answers: Receiver<Vec<u8>>,
    next: u32,
}

impl Drop for Live {
    fn drop(&mut self) {
        self.ask = None; // it sees the end of its input, removes its folder and ends
        for _ in 0..40 {
            if let Ok(Some(_)) = self.child.try_wait() {
                return;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        let _ = self.child.kill(); // it did not: only the process of this handle
        let _ = self.child.wait();
    }
}

#[derive(Default)]
struct Bridge {
    live: Option<Live>,
    starts: u32,
}

impl Bridge {
    fn start(&mut self) -> Option<()> {
        if self.starts >= STARTS_MAX {
            return None;
        }
        self.starts += 1;
        let (python, bridge) = places()?;
        let mut command = Command::new(python);
        command.args(["-I", "-B"]).arg(bridge).arg("--synthetic").env_clear();
        for name in ["SYSTEMROOT", "TEMP", "TMP"] {
            if let Some(value) = std::env::var_os(name) {
                command.env(name, value);
            }
        }
        command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).creation_flags(CREATE_NO_WINDOW);
        let mut child = command.spawn().ok()?;
        let (ask, out) = (child.stdin.take()?, child.stdout.take()?);
        let (send, answers) = channel();
        std::thread::spawn(move || {
            let mut out = BufReader::new(out);
            loop {
                let mut line = Vec::new();
                match out.by_ref().take(ANSWER_MAX).read_until(b'\n', &mut line) {
                    Ok(_) if line.ends_with(b"\n") => {
                        if send.send(line).is_err() {
                            return;
                        }
                    }
                    _ => return, // closed, or a line that is too long
                }
            }
        });
        let live = Live { child, ask: Some(ask), answers, next: 1 };
        let ready: Value = serde_json::from_slice(&live.answers.recv_timeout(START).ok()?).ok()?;
        if ready != json!({"v": PROTOCOL, "ready": true, "mode": "synthetic"}) {
            return None;
        }
        self.live = Some(live);
        Some(())
    }

    fn exchange(&mut self, op: &str, args: &Map<String, Value>) -> Option<Value> {
        if self.live.is_none() {
            self.start()?;
        }
        let live = self.live.as_mut()?;
        let id = live.next;
        live.next += 1;
        let mut line = serde_json::to_vec(&json!({"v": PROTOCOL, "id": id, "op": op, "args": args})).ok()?;
        line.push(b'\n');
        let ask = live.ask.as_mut()?;
        ask.write_all(&line).ok()?;
        ask.flush().ok()?;
        let answer: Value = serde_json::from_slice(&live.answers.recv_timeout(WAIT).ok()?).ok()?;
        (answer["v"] == PROTOCOL && answer["id"] == id).then_some(answer)
    }

    fn question(&mut self, op: &str, args: &Map<String, Value>) -> Result<Value, Value> {
        let Some(mut answer) = self.exchange(op, args) else {
            self.live = None; // late, closed or out of step: its next answer could be the one of another question
            return Err(refusal("BRIDGE_DOWN", true));
        };
        if answer["ok"] == true {
            self.starts = 0;
            return Ok(answer["result"].take());
        }
        Err(answer["error"].take())
    }
}

type Desk = Mutex<Bridge>;

#[tauri::command(async)]
fn ask(desk: State<Desk>, op: &str, args: Map<String, Value>) -> Result<Value, Value> {
    if !QUESTIONS.contains(&op) || serde_json::to_vec(&args).map_or(true, |a| a.len() > REQUEST_MAX - 256) {
        return Err(refusal("BAD_REQUEST", false));
    }
    desk.lock().map_err(|_| refusal("INTERNAL", false))?.question(op, &args)
}

fn main() {
    // The engine obeys its variables over ENGINE: with one of them another program could take away the rule of the network. The build of the
    // sources keeps them, because dev/window.ps1 -Part absent uses one to try the window without graphics.
    if option_env!("MCL_PYTHON").is_none() {
        for (name, _) in std::env::vars_os() {
            if name.to_string_lossy().to_ascii_uppercase().starts_with("WEBVIEW2_") {
                std::env::remove_var(name);
            }
        }
    }
    tauri::Builder::default()
        .manage(Desk::default())
        .invoke_handler(tauri::generate_handler![ask])
        .setup(|app| {
            WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("MCL")
                .inner_size(1440.0, 860.0)
                .min_inner_size(720.0, 520.0)
                .devtools(false)
                .incognito(true) // nothing of a session is kept by the engine
                .data_directory(fresh(app)?)
                .browser_accelerator_keys(true) // without them the engine does not make the text larger with Ctrl + and Ctrl -; main.ts leaves out the others
                .zoom_hotkeys_enabled(true)
                .additional_browser_args(ENGINE)
                .on_navigation(|url| url.scheme() == "http" && url.host_str() == Some("tauri.localhost"))
                .on_new_window(|_, _| NewWindowResponse::Deny)
                .on_download(|_, _| false)
                .on_permission_request(|_, _| PermissionResponse::Deny) // camera, microphone, position, clipboard, notices: MCL asks for none
                .build()?;
            Ok(())
        })
        .build(tauri::generate_context!("Tauri.toml"))
        .expect("the MCL window could not start")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                if let Ok(mut desk) = app.state::<Desk>().try_lock() {
                    desk.live = None; // a bridge that is busy sees the end of its input when this process ends
                }
            }
        });
}
