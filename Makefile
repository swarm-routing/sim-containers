# Copyright (c) 2026 Daniel Joppi (https://github.com/swarm-routing)
# SPDX-License-Identifier: GPL-2.0-only
#
# sim-containers: the org's standard targets (swarm-routing/.github#11). Every org
# repo has these same target names, with this repo's own commands behind them;
# `org-sync check` verifies the names are present, never the recipes. Add
# repo-only targets at the end. `make help` lists everything with a `## ` note.

NS3_IMAGE ?= ghcr.io/swarm-routing/ns3-dev:latest-debug
PLATFORM  ?=
# container kind: the image's Dockerfile and its build arguments
DOCKERFILE ?= docker/Dockerfile
BUILD_ARGS ?=

.DEFAULT_GOAL := help
# `check`'s prerequisites refresh the same ORG_DIR clone: never at once (make -j).
.NOTPARALLEL:
.PHONY: help build test lint format check clean shell ci headers org-sync-check org-tools dist

help: ## list the targets
	@awk 'BEGIN{FS=":.*## "} /^[a-zA-Z0-9_-]+:.*## /{printf "  %-16s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

build: ## build what this repo ships
	docker buildx build --load $(if $(PLATFORM),--platform $(PLATFORM)) -f $(DOCKERFILE) $(BUILD_ARGS) -t local/$(notdir $(CURDIR)):dev .

test: ## the fast tests CI runs on every PR; with no docker daemon the image steps are a SKIP line
	python3 -m unittest discover -s tools
	test/downstream.sh --check
	@if docker info > /dev/null 2>&1; then $(MAKE) build && test/run.sh local/$(notdir $(CURDIR)):dev; \
	else echo "SKIP (no docker daemon): make build, test/run.sh; the PR's publish-images run covers them"; fi

lint: ## static checks, no changes; a linter that is not installed is a SKIP line
	@run() { if command -v "$$1" > /dev/null; then echo "$$1"; "$$@"; else echo "SKIP ($$1 not installed): $$ci"; fi; }; \
	ci="the PR's CI runs it"; run shellcheck $$(git ls-files "*.sh") && run hadolint docker/Dockerfile && \
	ci="no CI job runs it, install it before you change a workflow" && run actionlint

format: ## apply the formatters
	@echo "make format: nothing to do in this repo (kind container)"

clean: ## remove build outputs
	docker image rm -f local/$(notdir $(CURDIR)):dev

shell: ## an interactive shell in the dev image with this repo at /src
	@command -v docker >/dev/null || { echo "make shell: docker not found (Docker Desktop, Colima, or docker.io)" >&2; exit 127; }
	docker run --rm -it -v "$(CURDIR):/src" -w /src $(if $(PLATFORM),--platform $(PLATFORM)) $(NS3_IMAGE) bash

headers: org-tools ## licence headers (org rule 1)
	"$(ORG_DIR)/tools/checks/check-headers.sh" --dual docker/ --dual test/smoke.sh --dual test/run.sh --dual test/structure.sh --dual test/integration.sh --dual test/profile.sh --dual test/unit.sh --dual test/downstream.sh --dual test/protocol.sh --dual test/patches.sh --dual tools/ --dual .github/workflows/ .

check: lint test headers org-sync-check ## everything CI gates on

ci: check ## exactly what CI runs

RELEASE_VERSION ?= $(shell sed -n 's/^version = "\(.*\)"/\1/p' .cz.toml)
dist: ## the release asset in dist/: the image pipeline's source tarball, checked
	tools/release/dist.sh $(RELEASE_VERSION) dist

# org-sync:begin org-tools
# The org tooling (check-headers, org-sync): a shallow clone, refreshed to ORG_REF,
# by default the template commit .github/org-sync.lock pins, as CI checks (#586).
ORG_DIR   ?= $(HOME)/.cache/swarm-routing/dotgithub
ORG_REF   ?= $(or $(shell sed -nE 's/^commit = "([0-9a-f]{40})"[[:space:]]*$$/\1/p' .github/org-sync.lock 2>/dev/null),main)
# make pre-push TITLE='type(scope): subject': the PR title rule of reusable-pr-title.yml
export TITLE
TITLE_RE  := ^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([a-z0-9._/-]+\))?!?: [^A-Z ](.*[^ ])?$$

.PHONY: org-tools org-sync-check pre-push

org-tools:  # the same templates CI checks against: refreshed to ORG_REF every time
	@[ -d "$(ORG_DIR)/.git" ] || { git init -q "$(ORG_DIR)" && git -C "$(ORG_DIR)" remote add origin https://github.com/swarm-routing/.github; }
	@git -C "$(ORG_DIR)" fetch -q --depth 1 origin $(ORG_REF) && git -C "$(ORG_DIR)" checkout -q --detach FETCH_HEAD

org-sync-check: org-tools ## org-managed files match the org templates
	python3 -I "$(ORG_DIR)/tools/org-sync/org_sync.py" check .

pre-push: check ## before every push: make check, then TITLE='type(scope): subject' (the PR title)
	@[ -n "$$TITLE" ] || { echo "make pre-push: pass TITLE='<the PR title>'" >&2; exit 2; }
	@printf '%s\n' "$$TITLE" | grep -Eq '$(TITLE_RE)' || { echo "PR title is not a lowercase Conventional Commit: $$TITLE" >&2; exit 1; }
	@echo "pre-push: ok ($$TITLE)"

.PHONY: doctor
doctor: ## this machine's tools against the versions CI runs (the org's tools/versions.env, go.mod), and the hosts the network steps need
	@$(MAKE) -s org-tools || echo "doctor: could not refresh $(ORG_DIR) (offline?): using it as it is" >&2
	@"$(ORG_DIR)/tools/doctor/doctor.sh" .

# ruff as reusable-python-ci.yml runs it (#997): the repository's own ruff config,
# else the org ruff.toml (from ORG_DIR); `ruff-setup` refreshes ORG_DIR and warns
# when the local ruff is not the org's RUFF_VERSION (tools/versions.env)
RUFF_CONFIG = $(if $(wildcard ruff.toml .ruff.toml)$(shell grep -qs '^\[tool\.ruff' pyproject.toml && echo own),,--config "$(ORG_DIR)/ruff.toml")
.PHONY: ruff-setup
ruff-setup:
	@$(MAKE) -s org-tools || echo "ruff-setup: could not refresh $(ORG_DIR) (offline?): using it as it is" >&2
	@want=$$(sed -n 's/^RUFF_VERSION=//p' "$(ORG_DIR)/tools/versions.env"); have=$$(ruff --version 2>/dev/null | cut -d' ' -f2); \
	  [ "$$have" = "$$want" ] || echo "ruff-setup: ruff $${have:-not found}, CI runs $$want: pip install ruff==$$want" >&2
# org-sync:end org-tools
