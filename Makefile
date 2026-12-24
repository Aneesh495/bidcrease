SHELL := /bin/sh
GO ?= go
PYTHON ?= python3
TSC ?= $(if $(wildcard node_modules/.bin/tsc),node_modules/.bin/tsc,tsc)
ADDR ?= 127.0.0.1:8080
EVENT ?= 2026
OUT ?= .build
export GOCACHE := $(abspath .cache/go)

.PHONY: bootstrap doctor build test data demo bench stress docs acceptance verify release season-audit season room replay train arena playtest
bootstrap: doctor build

doctor:
	@$(GO) version
	@$(TSC) --version
	@$(PYTHON) --version
	@uname -sm
	@df -k .
	@du -sk .
	@test -r data/catalog.json && printf '%s\n' 'Historical catalog present'
	@printf '%s\n' 'CPU execution profile. Strict historical readiness is checked by season-audit.'

build:
	@mkdir -p "$(OUT)"
	$(TSC) -p tsconfig.json
	$(GO) build -trimpath -o "$(OUT)/bidcrease" ./cmd/bidcrease

test:
	$(GO) test ./...
	$(TSC) -p tsconfig.json --noEmit
	$(PYTHON) tools/test_preview_package.py
	$(PYTHON) tools/test_import_catalog.py
	$(PYTHON) tools/test_verify_arena_usage.py
	$(PYTHON) tools/test_verify_json.py
	$(PYTHON) tools/verify.py data data
	$(PYTHON) tools/verify.py controls data/catalog.json > /dev/null

data: season-audit

season-audit:
	$(PYTHON) tools/verify.py data data --matrix

season:
	$(PYTHON) tools/verify.py data data --season "$(EVENT)"

room demo: build
	"$(OUT)/bidcrease" -addr "$(ADDR)" -diagnostic data/diagnostic.json -bidder data/diagnostic-model.json

replay:
	@test -n "$(ROOM_FILE)" || { printf '%s\n' 'Set ROOM_FILE to an exported diagnostic room journal'; exit 2; }
	$(PYTHON) tools/verify.py replay "$(ROOM_FILE)"

bench:
	$(GO) test ./internal/auction -run '^$$' -bench . -benchmem

stress:
	$(GO) test -race -count=5 ./internal/auction ./internal/room ./internal/transport

docs:
	$(PYTHON) tools/render_docs.py

train arena:
	$(GO) run ./cmd/bidlab -mode "$@" -output "$(OUT)/diagnostics"

playtest: build
	node tools/playtest.cjs "$(abspath $(OUT)/bidcrease)"

acceptance:
	$(PYTHON) tools/verify.py acceptance --run-id "$(RUN_ID)" --profile "$(PROFILE)"

verify:
	@test -n "$(EVIDENCE)" || { printf '%s\n' 'Set EVIDENCE to a full acceptance directory'; exit 2; }
	$(PYTHON) tools/verify.py evidence "$(EVIDENCE)"

release: build test docs
	$(PYTHON) tools/verify.py package --output "$(OUT)"
