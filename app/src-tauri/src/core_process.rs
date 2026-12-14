use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::{Condvar, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Manager};

const READY_PREFIX: &str = "OFFERSEER_READY ";
const START_TIMEOUT: Duration = Duration::from_secs(90); // first launch on the Surface can be slow
const STOP_GRACE: Duration = Duration::from_secs(5);

#[derive(Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct CoreConnection {
    pub base_url: String,
    pub token: String,
}

#[derive(Deserialize)]
struct ReadyLine {
    port: u16,
    token: String,
}

enum Status {
    Starting,
    Ready(CoreConnection),
    Failed(String),
}

pub struct CoreProcess {
    status: Mutex<Status>,
    changed: Condvar,
    child: Mutex<Option<Child>>,
    stdin: Mutex<Option<ChildStdin>>,
}

impl CoreProcess {
    pub fn new() -> Self {
        Self {
            status: Mutex::new(Status::Starting),
            changed: Condvar::new(),
            child: Mutex::new(None),
            stdin: Mutex::new(None),
        }
    }

    fn set(&self, status: Status) {
        *self.status.lock().unwrap() = status;
        self.changed.notify_all();
    }

    pub fn start(self: &std::sync::Arc<Self>, app: &AppHandle) {
        let mut cmd = match core_command(app) {
            Ok(cmd) => cmd,
            Err(e) => return self.set(Status::Failed(e)),
        };
        cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::inherit());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }

        let mut child = match cmd.spawn() {
            Ok(child) => child,
            Err(e) => return self.set(Status::Failed(format!("could not start the OfferSeer core: {e}"))),
        };
        let stdout = child.stdout.take().expect("stdout is piped");
        *self.stdin.lock().unwrap() = child.stdin.take();
        *self.child.lock().unwrap() = Some(child);

        let me = std::sync::Arc::clone(self);
        thread::spawn(move || {
            let mut lines = BufReader::new(stdout).lines();
            let mut announced = false;
            for line in lines.by_ref() {
                let Ok(line) = line else { break };
                if !announced {
                    if let Some(json) = line.strip_prefix(READY_PREFIX) {
                        announced = true;
                        match serde_json::from_str::<ReadyLine>(json) {
                            Ok(r) => me.set(Status::Ready(CoreConnection {
                                base_url: format!("http://127.0.0.1:{}", r.port),
                                token: r.token,
                            })),
                            Err(e) => me.set(Status::Failed(format!("bad ready line from core: {e}"))),
                        }
                    }
                }
                // Keep draining stdout so the core never blocks on a full pipe.
            }
            if !announced {
                me.set(Status::Failed("the OfferSeer core exited before it was ready".into()));
            }
        });
    }

    /// Blocks until the core is ready (or failed, or timed out).
    pub fn wait_ready(&self) -> Result<CoreConnection, String> {
        let deadline = Instant::now() + START_TIMEOUT;
        let mut status = self.status.lock().unwrap();
        loop {
            match &*status {
                Status::Ready(c) => return Ok(c.clone()),
                Status::Failed(e) => return Err(e.clone()),
                Status::Starting => {}
            }
            let now = Instant::now();
            if now >= deadline {
                return Err("the OfferSeer core did not start in time".into());
            }
            status = self.changed.wait_timeout(status, deadline - now).unwrap().0;
        }
    }

    /// Close stdin (the core then exits by itself); kill it if it hasn't gone after a grace period.
    pub fn stop(&self) {
        drop(self.stdin.lock().unwrap().take());
        let Some(mut child) = self.child.lock().unwrap().take() else { return };
        let deadline = Instant::now() + STOP_GRACE;
        while Instant::now() < deadline {
            if let Ok(Some(_)) = child.try_wait() {
                return;
            }
            thread::sleep(Duration::from_millis(100));
        }
        let _ = child.kill();
        let _ = child.wait();
    }
}

/// Development: run the core from the repo with uv. Release: the bundled PyInstaller build.
fn core_command(app: &AppHandle) -> Result<Command, String> {
    if cfg!(debug_assertions) {
        let core_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../core");
        let mut cmd = Command::new("uv");
        cmd.args(["run", "--quiet", "python", "-m", "offerseer_core"]).current_dir(core_dir);
        Ok(cmd)
    } else {
        let exe = if cfg!(windows) { "offerseer-core.exe" } else { "offerseer-core" };
        let path = app
            .path()
            .resource_dir()
            .map_err(|e| e.to_string())?
            .join("core")
            .join(exe);
        if !path.exists() {
            return Err(format!("OfferSeer core not found at {}", path.display()));
        }
        Ok(Command::new(path))
    }
}
