# Install dependencies for the project
.PHONY: install
install:
ifeq ($(OS),Windows_NT)
	@echo "Checking Node.js installation..."
	@powershell -Command "if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Write-Host 'Error: Node.js is not installed. Please install Node.js >=22.11.0 from https://nodejs.org/'; exit 1 }"
	npm ci
else ifeq ($(CI),true)
# CI installs Node with actions/setup-node from the same .nvmrc, so there is nothing
# left for nvm to do. Skipping it also keeps a remote installer out of the build,
# which matters once a workflow builds the wheel in a job that can publish it.
	npm ci
else
	curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.1/install.sh | bash
	bash -c 'export NVM_DIR="$${HOME}/.nvm"; \
	[ -s "$$NVM_DIR/nvm.sh" ] && . "$$NVM_DIR/nvm.sh"; \
	nvm install; \
	nvm use; \
	npm ci;'
endif

.PHONY: build
build: install
ifeq ($(OS),Windows_NT)
	npm run build
else
	bash -c 'export NVM_DIR="$${HOME}/.nvm"; \
	[ -s "$$NVM_DIR/nvm.sh" ] && . "$$NVM_DIR/nvm.sh"; \
	nvm install; \
	nvm use; \
	npm run build'
endif

# Generates the language and API client sources, without the production bundle.
.PHONY: prebuild
prebuild:
ifeq ($(OS),Windows_NT)
	npm run prebuild
else
	bash -c 'export NVM_DIR="$${HOME}/.nvm"; \
	[ -s "$$NVM_DIR/nvm.sh" ] && . "$$NVM_DIR/nvm.sh"; \
	nvm use; \
	npm run prebuild'
endif

# Fast build: skips npm ci, nvm install, and langium generate.
# Assumes node_modules and generated language files are up to date.
.PHONY: build-dirty
build-dirty:
ifeq ($(OS),Windows_NT)
	npm run build-dirty
else
	bash -c 'export NVM_DIR="$${HOME}/.nvm"; \
	[ -s "$$NVM_DIR/nvm.sh" ] && . "$$NVM_DIR/nvm.sh"; \
	nvm use; \
	npm run build-dirty'
endif

.PHONY: static-checks
static-checks:
ifeq ($(OS),Windows_NT)
	npm run static-checks
else
	bash -c 'export NVM_DIR="$${HOME}/.nvm"; \
	[ -s "$$NVM_DIR/nvm.sh" ] && . "$$NVM_DIR/nvm.sh"; \
	nvm use; \
	npm run static-checks'
endif

.PHONY: format
format:
ifeq ($(OS),Windows_NT)
	npm run format
else
	bash -c 'export NVM_DIR="$${HOME}/.nvm"; \
	[ -s "$$NVM_DIR/nvm.sh" ] && . "$$NVM_DIR/nvm.sh"; \
	nvm use; \
	npm run format'
endif

# Extra arguments for Vitest, for example `make test VITEST_ARGS="--bail=1"`.
VITEST_ARGS ?=
# Passed through the environment and `eval` so that quoted arguments survive.
export VITEST_ARGS

.PHONY: test
test:
ifeq ($(OS),Windows_NT)
	npm run test:unit -- --run $(VITEST_ARGS)
else
	bash -c 'export NVM_DIR="$${HOME}/.nvm"; \
	[ -s "$$NVM_DIR/nvm.sh" ] && . "$$NVM_DIR/nvm.sh"; \
	nvm use; \
	eval "npm run test:unit -- --run $$VITEST_ARGS"'
endif

# Full-suite line coverage for the Fast Track coverage guardrail, which reads
# coverage/coverage-final.json rather than running tests itself.
.PHONY: test-coverage
test-coverage:
ifeq ($(OS),Windows_NT)
	npm run test:unit -- --run --coverage --coverage.reporter=json --coverage.reportOnFailure
else
	bash -c 'export NVM_DIR="$${HOME}/.nvm"; \
	[ -s "$$NVM_DIR/nvm.sh" ] && . "$$NVM_DIR/nvm.sh"; \
	nvm use; \
	npm run test:unit -- --run --coverage --coverage.reporter=json --coverage.reportOnFailure'
endif
