.PHONY: test
test:
	$(MAKE) -C lightly_studio test
	$(MAKE) -C lightly_studio_serve test
	$(MAKE) -C lightly_studio_view test

.PHONY: lint
lint:
	$(MAKE) -C lightly_studio lint
	$(MAKE) -C lightly_studio_serve lint
	$(MAKE) -C lightly_studio_view lint

.PHONY: format
format:
	$(MAKE) -C lightly_studio format
	$(MAKE) -C lightly_studio_serve format
	$(MAKE) -C lightly_studio_view format

# The Python members are checked together, so that one command covers every Python package no
# matter how many siblings there are.
PYTHON_MEMBERS := lightly_studio lightly_studio_serve

# Base ref used by the local Fast Track guardrail check. Override it for a
# stacked branch, for example: make fasttrack-check BASE_REF=origin/my-branch.
BASE_REF ?= origin/main

.PHONY: static-checks
static-checks:
	for member in $(PYTHON_MEMBERS); do $(MAKE) -C $$member static-checks || exit 1; done

.PHONY: type-check
type-check:
	for member in $(PYTHON_MEMBERS); do $(MAKE) -C $$member type-check || exit 1; done

.PHONY: lint-fix
lint-fix:
	for member in $(PYTHON_MEMBERS); do $(MAKE) -C $$member lint-fix || exit 1; done

# Run the same frontend coverage report and Fast Track guardrails used by CI. The
# guardrails still run when the frontend suite fails so the final output explains
# both failures; the target fails if the suite or any guardrail fails.
.PHONY: fasttrack-check
fasttrack-check:
	@frontend_tests_passed=true; \
	if ! $(MAKE) -C lightly_studio export-schema export-version \
		|| ! $(MAKE) -C lightly_studio_view install \
		|| ! npm --prefix lightly_studio_view run prebuild; then frontend_tests_passed=false; fi; \
	if [ "$$frontend_tests_passed" = true ] && ! $(MAKE) -C lightly_studio_view test-coverage; then frontend_tests_passed=false; fi; \
	FRONTEND_COVERAGE_JSON="$(CURDIR)/lightly_studio_view/coverage/coverage-final.json" \
	FRONTEND_TESTS_PASSED=$$frontend_tests_passed \
	BASE_REF="$(BASE_REF)" \
	$(MAKE) -C fast_track run-guardrails; \
	guardrails_status=$$?; \
	if [ "$$frontend_tests_passed" != true ] || \
		[ $$guardrails_status -ne 0 ]; then exit 1; fi

.PHONY: build
build:
	$(MAKE) -C lightly_studio build
	$(MAKE) -C lightly_studio_serve build

.PHONY: download-example-dataset
download-example-dataset:
ifeq ($(OS),Windows_NT)
	@powershell -Command "if (-not (Test-Path lightly_studio\datasets)) { New-Item -ItemType Directory -Path lightly_studio\datasets | Out-Null }"
	git clone --depth=1 https://github.com/lightly-ai/dataset_examples_studio.git tmp_dataset_repo
	@powershell -Command "Copy-Item -Path tmp_dataset_repo\* -Destination lightly_studio\datasets\ -Recurse -Force"
	@powershell -Command "Remove-Item -Path tmp_dataset_repo -Recurse -Force"
else
	mkdir -p lightly_studio/datasets
	git clone --depth=1 https://github.com/lightly-ai/dataset_examples_studio.git tmp_dataset_repo
	cp -r tmp_dataset_repo/* lightly_studio/datasets
	rm -rf tmp_dataset_repo
endif
