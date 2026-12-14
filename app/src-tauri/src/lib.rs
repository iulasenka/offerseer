//! OfferSeer window. Starts the Python core as a child process, hands its port and per-launch token
//! to the UI, and makes sure the core stops when the window does.
//!
//! Protocol (see core/src/offerseer_core/__main__.py):
//! - the core prints one line: `OFFERSEER_READY {"port": N, "token": "..."}`
//! - we keep its stdin open; closing it (normal exit or crash) tells the core to shut down.

mod core_process;

use std::sync::Arc;

use core_process::{CoreConnection, CoreProcess};
use tauri::{Manager, RunEvent};

#[tauri::command]
async fn core_connection(core: tauri::State<'_, Arc<CoreProcess>>) -> Result<CoreConnection, String> {
    let core = Arc::clone(&core);
    tauri::async_runtime::spawn_blocking(move || core.wait_ready())
        .await
        .map_err(|e| e.to_string())?
}

pub fn run() {
    let app = tauri::Builder::default()
        .setup(|app| {
            let core = Arc::new(CoreProcess::new());
            core.start(app.handle());
            app.manage(core);
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![core_connection])
        .build(tauri::generate_context!())
        .expect("error while building OfferSeer");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            if let Some(core) = handle.try_state::<Arc<CoreProcess>>() {
                core.stop();
            }
        }
    });
}
