# OfferSeer developer commands. Run `make help`.
CORE_PORT ?= 8765
DEV_DATA  ?= $(CURDIR)/.offerseer-dev
# Ubuntu 24.04 ships WebKitGTK 4.1; Wails needs this tag to use it.
WAILS_TAGS ?= webkit2_41

# Every target that runs the UI toolchain checks the Node version first.
CHECK_NODE = @node scripts/check-node.mjs

.PHONY: help check-node setup dev dev-web seed unseed test lint format build-core build

check-node: ## Check that Node.js is new enough (22.12+)
	$(CHECK_NODE)

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  %-11s %s\n",$$1,$$2}'

setup: ## Install Python, UI and Go dependencies
	$(CHECK_NODE)
	cd core && uv sync
	cd app/frontend && npm ci
	cd app && go mod download

dev: ## Open the desktop app (needs Go, Wails CLI and WebKitGTK; uses your real data folder)
	$(CHECK_NODE)
	cd app && wails dev -tags $(WAILS_TAGS)

dev-web: ## UI in a browser at http://127.0.0.1:1420, with a throwaway data folder (.offerseer-dev)
	$(CHECK_NODE)
	cd core && uv run --quiet python scripts/dev_web.py --port $(CORE_PORT) --data-dir "$(DEV_DATA)"

seed: ## Add the 70 sample applications to your data folder (replaces earlier sample ones; yours are untouched)
	cd core && uv run python -m offerseer_core.seed $(if $(DATA),--data-dir "$(DATA)")

unseed: ## Remove the sample applications from your data folder (yours are untouched)
	cd core && uv run python -m offerseer_core.seed --remove $(if $(DATA),--data-dir "$(DATA)")

test: ## Run all automated tests
	$(CHECK_NODE)
	cd core && uv run pytest
	cd app/frontend && npx vitest run
	@# main.go embeds frontend/dist, so it must hold at least one file to compile
	@if command -v go >/dev/null; then cd app && mkdir -p frontend/dist && touch frontend/dist/.gitkeep && go test . ./internal/...; else echo "go not installed: skipping Go tests"; fi

lint: ## Lint and type-check
	$(CHECK_NODE)
	cd core && uv run ruff check . && uv run ruff format --check .
	cd app/frontend && npx tsc --noEmit
	@if command -v go >/dev/null; then cd app && test -z "$$(gofmt -l main.go app.go core_cmd_*.go internal)" && go vet ./internal/...; fi

format: ## Auto-format Python and Go
	cd core && uv run ruff check --fix . && uv run ruff format .
	@if command -v go >/dev/null; then cd app && gofmt -w main.go app.go core_cmd_*.go internal; fi

build-core: ## Package the Python core (PyInstaller, folder mode) into core/dist/offerseer-core
	cd core && uv run python packaging/build_sidecar.py

build: build-core ## Build the app for this OS into app/build/bin (OfferSeer + core/)
	$(CHECK_NODE)
	cd app && wails build -clean -tags $(WAILS_TAGS)
	cp -r core/dist/offerseer-core app/build/bin/core
