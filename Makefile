# OfferSeer developer commands. Run `make help`.
CORE_PORT ?= 8765
DEV_DATA  ?= $(CURDIR)/.offerseer-dev

.PHONY: help setup dev dev-web test lint format build-core build

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  %-11s %s\n",$$1,$$2}'

setup: ## Install Python and UI dependencies
	cd core && uv sync
	cd app && npm ci

dev: ## Open the desktop app (needs Rust and WebKitGTK; uses your real data folder)
	cd app && npx tauri dev

dev-web: ## UI in a browser at http://127.0.0.1:1420, with a throwaway data folder (.offerseer-dev)
	cd core && uv run --quiet python scripts/dev_web.py --port $(CORE_PORT) --data-dir "$(DEV_DATA)"

test: ## Run all automated tests
	cd core && uv run pytest
	cd app && npx vitest run

lint: ## Lint and type-check (Rust too, if cargo is installed)
	cd core && uv run ruff check . && uv run ruff format --check .
	cd app && npx tsc --noEmit
	@if command -v cargo >/dev/null; then cd app/src-tauri && cargo fmt --check; fi

format: ## Auto-format Python (and Rust, if installed)
	cd core && uv run ruff check --fix . && uv run ruff format .
	@if command -v cargo >/dev/null; then cd app/src-tauri && cargo fmt; fi

build-core: ## Package the Python core for bundling (PyInstaller, folder mode)
	cd core && uv run python packaging/build_sidecar.py

build: build-core ## Build installers for this OS into app/src-tauri/target/release/bundle
	cd app && npx tauri build --config src-tauri/tauri.bundle.conf.json
