SHELL := /bin/bash
TEST_AW := http://127.0.0.1:5666
AW_RUST := /opt/activitywatch/aw-server-rust/aw-server-rust
PROVIDER ?= mock

.PHONY: install install-test setup test seed test-server-up doctor coach serve fmt verify

install:              ## one-command setup: deps, build, config, sign-in, services
	./scripts/install.sh

install-test:         ## dry-run the installer in a throwaway dir (no impact on your setup)
	./scripts/install.sh --dry-run

setup:                ## install backend deps (uv) and frontend deps (npm) only
	cd backend && uv sync
	cd frontend && npm install || true

test:                 ## run the hermetic backend test suite (mock provider, no server)
	cd backend && uv run pytest

test-server-up:       ## ensure a testing aw-server-rust is running on 5666
	@curl -sf $(TEST_AW)/api/0/info >/dev/null 2>&1 || ( nohup $(AW_RUST) --testing >/tmp/mosaic-aw-testing.log 2>&1 & )
	@curl -s --retry 30 --retry-delay 1 --retry-connrefused $(TEST_AW)/api/0/info >/dev/null && echo "testing AW up on 5666"

seed: test-server-up  ## inject a synthetic day into the testing store
	cd backend && uv run mosaic seed --url $(TEST_AW)

verify: seed          ## seed + run a coaching pass against the testing store
	cd backend && uv run mosaic coach run --date today --provider $(PROVIDER) --aw-url $(TEST_AW)

doctor:               ## health checklist
	cd backend && uv run mosaic doctor

coach:                ## coach the live store (PROVIDER=openrouter for the real model)
	cd backend && uv run mosaic coach run --date today --provider $(PROVIDER)

serve:                ## run the FastAPI backend on :6969
	cd backend && uv run mosaic serve

fmt:                  ## format + lint
	cd backend && uv run ruff check --fix . && uv run ruff format .

shots:                ## capture dashboard screenshots into docs/images/ (use a SEEDED instance — see docs/images/README.md)
	cd tools/visual && npm install --silent && npx playwright install chromium >/dev/null 2>&1 || true
	cd tools/visual && node shot-views.mjs $(BASE)
