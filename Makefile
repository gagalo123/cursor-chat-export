# cursor-chat-export — convenience Makefile.
#
# Common targets:
#
#   make install         # pip install --user .  (current user, no sudo)
#   make install-pipx    # pipx install .        (isolated venv, recommended)
#   make install-system  # pip install . into /usr/local (needs sudo)
#   make uninstall
#
#   make deb             # build a .deb in ../ (needs build deps below)
#   make install-deb     # build + apt-install the .deb (needs sudo)
#
#   make wheel           # build a wheel into dist/
#   make sdist           # build a source distribution into dist/
#   make clean           # remove build artifacts
#
# Build dependencies for `make deb` on Debian/Ubuntu:
#   sudo apt install build-essential debhelper dh-python python3-all python3-hatchling \
#                    pybuild-plugin-pyproject devscripts

PYTHON      ?= python3
PIP         ?= $(PYTHON) -m pip
PACKAGE     := cursor-chat-export
VERSION     := $(shell awk -F\" '/^version *=/ {print $$2; exit}' pyproject.toml)

.PHONY: help install install-pipx install-system install-dev uninstall \
        wheel sdist deb install-deb clean check \
        lint format typecheck pre-commit-install pre-commit-run ci

help:
	@awk 'BEGIN{FS=":.*##"} /^[a-zA-Z_-]+:.*##/{printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## pip install --user (no sudo, drops binary into ~/.local/bin)
	$(PIP) install --user .

install-pipx: ## pipx install (isolated venv, recommended)
	pipx install --force .

install-system: ## pip install into /usr/local (needs sudo)
	sudo $(PIP) install --prefix=/usr/local --break-system-packages .

install-dev: ## editable install with dev tooling (ruff, mypy, pre-commit)
	$(PIP) install -e ".[dev]"

uninstall: ## remove the package via pip
	-$(PIP) uninstall -y $(PACKAGE)
	-pipx uninstall $(PACKAGE) 2>/dev/null || true

wheel: ## build a wheel into dist/
	$(PYTHON) -m build --wheel

sdist: ## build a source distribution into dist/
	$(PYTHON) -m build --sdist

deb: ## build a .deb in the parent directory
	dpkg-buildpackage -us -uc -b
	@echo
	@echo "Built artifacts (in parent directory):"
	@ls -la ../$(PACKAGE)*.deb ../$(PACKAGE)*.changes 2>/dev/null || true

install-deb: deb ## build + install the .deb (needs sudo)
	sudo apt install -y ../$(PACKAGE)_$(VERSION)-1_all.deb

check: ## quick import + --help smoke test
	PYTHONPATH=src $(PYTHON) -m cursor_chat_export --help >/dev/null
	@echo "OK: package imports and --help works"

lint: ## ruff lint + format check
	ruff check .
	ruff format --check .

format: ## auto-fix lint issues + format
	ruff check --fix .
	ruff format .

typecheck: ## mypy on src/
	mypy

pre-commit-install: ## install git hooks managed by pre-commit
	pre-commit install

pre-commit-run: ## run all pre-commit hooks against the whole tree
	pre-commit run --all-files

ci: lint typecheck check ## what GitHub Actions runs locally (no .deb build)

clean: ## remove build artifacts
	rm -rf build/ dist/ *.egg-info src/*.egg-info
	rm -rf debian/.debhelper debian/$(PACKAGE) debian/files \
	       debian/*.substvars debian/*.debhelper.log \
	       debian/debhelper-build-stamp
	find . -type d -name __pycache__ -not -path './.git/*' -exec rm -rf {} + 2>/dev/null || true
	@echo "cleaned."
