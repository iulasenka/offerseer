# OfferSeer developer commands. Run `make help`.
CORE_PORT ?= 8765
DEV_DATA  ?= $(CURDIR)/.offerseer-dev
# Ubuntu 24.04 ships WebKitGTK 4.1; Wails needs this tag to use it.
WAILS_TAGS ?= webkit2_41

.PHONY: help setup dev dev-sample dev-web seed test lint format build-core build

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  %-11s %s\n",$$1,$$2}'

setup: ## Install Python, UI and Go dependencies
	cd core && uv sync
	cd app/frontend && npm ci
	cd app && go mod download

dev: ## Open the desktop app (needs Go, Wails CLI and WebKitGTK; uses your real data folder)
	cd app && wails dev -tags $(WAILS_TAGS)

dev-sample: ## Open the desktop app on the sample data in .offerseer-dev (run `make seed` first)
	cd app && OFFERSEER_DATA_DIR="$(DEV_DATA)" wails dev -tags $(WAILS_TAGS)

dev-web: ## UI in a browser at http://127.0.0.1:1420, with a throwaway data folder (.offerseer-dev)
	cd core && uv run --quiet python scripts/dev_web.py --port $(CORE_PORT) --data-dir "$(DEV_DATA)"

seed: ## Fill the throwaway data folder (.offerseer-dev) with the 70 sample applications (resets it)
	cd core && uv run python -m offerseer_core.seed --data-dir "$(DEV_DATA)" --reset

test: ## Run all automated tests
	cd core && uv run pytest
	cd app/frontend && npx vitest run
	@if command -v go >/dev/null; then cd app && go test ./internal/...; else echo "go not installed: skipping Go tests"; fi

lint: ## Lint and type-check
	cd core && uv run ruff check . && uv run ruff format --check .
	cd app/frontend && npx tsc --noEmit
	@if command -v go >/dev/null; then cd app && test -z "$$(gofmt -l main.go app.go core_cmd_*.go internal)" && go vet ./internal/...; fi

format: ## Auto-format Python and Go
	cd core && uv run ruff check --fix . && uv run ruff format .
	@if command -v go >/dev/null; then cd app && gofmt -w main.go app.go core_cmd_*.go internal; fi

build-core: ## Package the Python core (PyInstaller, folder mode) into core/dist/offerseer-core
	cd core && uv run python packaging/build_sidecar.py

build: build-core ## Build the app for this OS into app/build/bin (OfferSeer + core/)
	cd app && wails build -clean -tags $(WAILS_TAGS)
	cp -r core/dist/offerseer-core app/build/bin/core
