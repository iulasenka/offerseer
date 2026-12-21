# OfferSeer

A private, local-first desktop app for your job search. It tracks applications, conversion rates,
feedback and interviews across job boards, and helps you find the skills and experience to work on.

Your data stays on your device. Encrypted backup and sync between your devices through your own Google
Drive are planned (Stages 5 and 7). Computation runs locally; cloud AI, also planned, will only be used
when you ask for it, item by item.

- Design: [docs/DESIGN.md](docs/DESIGN.md) · Mockups: [docs/mockups](docs/mockups)
- Build plan and progress: [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md)
- Connecting Gmail (Google account setup, app passwords, troubleshooting): [docs/GMAIL_SETUP.md](docs/GMAIL_SETUP.md)

## Layout

| Folder | What's in it |
|---|---|
| `app/` | The desktop window: Go shell (Wails v2: `main.go`, `app.go`, `internal/core`) and the React + TypeScript UI (`frontend/`) |
| `core/` | Python core: local API on 127.0.0.1, SQLite database and migrations, keyring access |
| `docs/` | Design, mockups, implementation plan |

## Run it

### Linux workstation (one-time setup)

```bash
# Window system libraries (Ubuntu 24.04)
sudo apt install build-essential pkg-config libgtk-3-dev libwebkit2gtk-4.1-dev
# Go 1.26+ from https://go.dev/dl/, then the Wails CLI
go install github.com/wailsapp/wails/v2/cmd/wails@v2.17.2
wails doctor   # checks everything is in place (see note below)
# Node.js 26 LTS via nvm (Ubuntu's own nodejs package is 18, too old)
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
source ~/.bashrc && nvm install 26 && nvm alias default 26
# uv (Python) is also needed: https://docs.astral.sh/uv/
make setup
# Optional: local AI for sorting emails the rules don't recognise (runs only on this computer)
curl -fsSL https://ollama.com/install.sh | sh && ollama pull llama3.1:8b
```

`wails doctor` may report **"Required dependencies missing: libwebkit"** on Ubuntu 24.04. It looks for
WebKitGTK 4.0, which 24.04 no longer ships; OfferSeer builds against 4.1 (`make dev` passes the
`webkit2_41` tag), so the warning can be ignored once `libwebkit2gtk-4.1-dev` is installed.
The optional `nsis` it suggests is only for building Windows installers, which CI does.

### Every day

| Command | What it does |
|---|---|
| `make dev` | Opens the desktop app. Uses your real data folder. |
| `make dev-web` | The UI in a browser at http://127.0.0.1:1420, with a throwaway data folder (`.offerseer-dev/`). No Go needed. |
| `make seed` | Adds 70 sample applications to your data folder; running it again replaces them, never your own. |
| `make unseed` | Removes the sample applications; yours stay. |
| `make test` | All automated tests |
| `make lint` | Linters and type checks |
| `make build` | The app for this OS in `app/build/bin` |

### Windows (Surface)

Download the installer from the **OfferSeer-Windows** artifact of the latest CI run, and install it.
It installs for your user only (no admin rights) into `%LOCALAPPDATA%\Programs\OfferSeer`.
No developer tools are needed on the Surface.

## Where your data lives

| OS | Folder |
|---|---|
| Linux | `~/.local/share/OfferSeer` |
| Windows | `%LOCALAPPDATA%\OfferSeer` |

Passwords and sign-in tokens are kept in the OS keyring (GNOME Keyring / Windows Credential Manager),
never in the data folder. Settings in the app shows both.
