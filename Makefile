PYTHON39 ?= env/python39/bin/python
WEB_PYTHON ?= env/bin/python
WEB_BIND ?= localhost:8866
WEB_MOUNT_PATH ?= /pui
WEB_ALLOW_HOSTS ?= *
WEB_TRUSTED_PROXIES ?= 127.0.0.0/8 ::1/128 unix
NODE ?= node
NPX ?= npx
LVGL_PYTHON ?= env/bin/python
LVGL_PATH ?= $(CURDIR)/lvgl-9.6.0
CMAKE ?= cmake
JOBS ?= $(shell nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)

runall:
	make pyside6 &
	make tkinter &
	make flet &
	make textual

tkinter:
	python3 -m PUI.cookbook tkinter

flet:
	python3 -m PUI.cookbook flet

pyside6:
	python3 -m PUI.cookbook PySide6

.PHONY: textual textual_dev
textual:
	python3 -m PUI.cookbook textual

textual_dev:
	PUI_BACKEND=textual textual run --dev PUI.cookbook.textual_app

wx:
	python3 -m PUI.cookbook wx

# build_lvgl_% stays non-phony: make skips pattern rules for phony targets.
.PHONY: lvgl-checkout lvgl_sdl2 lvgl_x11 lvgl_test build_lvgl_spi_pi_zero_w build_lvgl_spi_pi_zero_2w
lvgl-checkout:
	@if [ ! -f "$(LVGL_PATH)/lvgl.h" ]; then \
		git clone --depth 1 --branch v9.6.0 https://github.com/lvgl/lvgl.git "$(LVGL_PATH)"; \
	fi

# Each driver gets its own LVGL build dir and extension module
# (PUI/lvgl/liblvgl_sdl2*.so, PUI/lvgl/liblvgl_x11*.so), so both can coexist.
# PUI.lvgl picks the build matching PUI_LVGL_DRIVER (or PUI_LVGL_LIB).
build_lvgl_%: lvgl-checkout
	$(CMAKE) -S csrc -B build-lvgl-$* \
		-DPUI_LVGL_SOURCE_DIR="$(LVGL_PATH)" \
		-DPUI_DRV_SDL2=$(if $(filter sdl2,$*),ON,OFF) \
		-DPUI_DRV_X11=$(if $(filter x11,$*),ON,OFF) \
		-DPUI_DRV_SPI=$(if $(filter spi,$*),ON,OFF)
	$(CMAKE) --build build-lvgl-$* -j $(JOBS)
	LVGL_PATH=$(LVGL_PATH) PUI_DRV=$* PUI_LVGL_BUILD_DIR=$(CURDIR)/build-lvgl-$* $(LVGL_PYTHON) PUI/lvgl/build_lvgl_cffi.py

# Cross-compiled spi build for a Raspberry Pi with clang and a Raspberry Pi OS
# sysroot, matching the Python of the release Raspberry Pi Imager offers
# (PI_OS_SUITE overrides it). See csrc/pi_cross.py.
build_lvgl_spi_pi_zero_w build_lvgl_spi_pi_zero_2w: lvgl-checkout
	CMAKE=$(CMAKE) LVGL_PATH=$(LVGL_PATH) $(LVGL_PYTHON) csrc/pi_cross.py $(patsubst build_lvgl_spi_%,%,$@)

lvgl_sdl2: build_lvgl_sdl2
	PUI_LVGL_DRIVER=sdl2 $(LVGL_PYTHON) -m PUI.cookbook lvgl

lvgl_x11: build_lvgl_x11
	PUI_LVGL_DRIVER=x11 $(LVGL_PYTHON) -m PUI.cookbook lvgl

# Headless interaction tests, open/close in real SDL2/X11 windows (X11 on a
# private Xvfb; skipped when unavailable), and PNG snapshots of every page.
lvgl_test:
	PYTHONPATH=. $(LVGL_PYTHON) tests/lvgl_cookbook.py
	PYTHONPATH=. $(LVGL_PYTHON) tests/lvgl_native_windows.py
	PYTHONPATH=. $(LVGL_PYTHON) tests/lvgl_panels.py
	PYTHONPATH=. $(LVGL_PYTHON) tests/lvgl_cookbook_snapshots.py build-lvgl-snapshots

debug:
	# pip3 install textual-dev
	./env/bin/textual console -x SYSTEM -x EVENT -x DEBUG -x INFO

.PHONY: publish
publish: web-build
	rm -rf build dist
	python3 setup.py sdist bdist_wheel
	python3 -m twine upload dist/*

.PHONY: check-python39
check-python39:
	$(PYTHON39) -c 'import sys, PySide6; assert sys.version_info[:2] == (3, 9), "Use Python 3.9"; assert PySide6.__version__ == "6.7.2", "Use PySide6 6.7.2 for this compatibility baseline"'
	PYTHONPATH=tests QT_QPA_PLATFORM=offscreen $(PYTHON39) -m unittest -v \
		pyside6_regression pyside6_canvas pyside6_tabs pyside6_views table_ragged tree_sync scroll_sync \
		signature_regression decorator_signatures dom_lifecycle optional_binding \
		timeline_regression combobox_binding_regression state_binding_lifetime state_threading

# Shared setup for both browser targets; cached installs remain up to date.
.PHONY: browser-deps
browser-deps:
	mkdir -p env/web-client
	cp browser-client/package.json browser-client/pnpm-lock.yaml browser-client/pnpm-workspace.yaml env/web-client/
	$(NPX) --yes pnpm@11.25.0 --dir env/web-client install --ignore-scripts --frozen-lockfile

.PHONY: build web web-build
build: web-build pyodide-build

web: web-build
	$(WEB_PYTHON) -m PUI.cookbook web --bind "$(WEB_BIND)" --mount-path "$(WEB_MOUNT_PATH)" $(foreach host,$(WEB_ALLOW_HOSTS),--allow-host "$(host)") $(if $(strip $(WEB_TRUSTED_PROXIES)),$(foreach proxy,$(WEB_TRUSTED_PROXIES),--trusted-proxy "$(proxy)"),--no-trusted-proxy)

web-build: browser-deps
	$(NODE) browser-client/build.mjs

.PHONY: pyodide pyodide-build
pyodide-build: browser-deps
	$(WEB_PYTHON) -m PUI.cookbook.build_pyodide
	$(NODE) browser-client/build-pyodide.mjs

pyodide: pyodide-build
	$(WEB_PYTHON) -m http.server 8868 --bind localhost --directory dist/pyodide

# AI development keeps the cookbook in a restartable application process.
.PHONY: pyside6_codex pyside6_claude wx_codex wx_claude tkinter_codex tkinter_claude flet_codex flet_claude web_codex web_claude
pyside6_codex pyside6_claude:
	$(WEB_PYTHON) -m PUI.cookbook PySide6 --$(lastword $(subst _, ,$@))

wx_codex wx_claude:
	$(WEB_PYTHON) -m PUI.cookbook wx --$(lastword $(subst _, ,$@))

tkinter_codex tkinter_claude:
	$(WEB_PYTHON) -m PUI.cookbook tkinter --$(lastword $(subst _, ,$@))

flet_codex flet_claude:
	$(WEB_PYTHON) -m PUI.cookbook flet --$(lastword $(subst _, ,$@))

web_codex web_claude: web-build
	$(WEB_PYTHON) -m PUI.cookbook web --bind "$(WEB_BIND)" --mount-path "$(WEB_MOUNT_PATH)" $(foreach host,$(WEB_ALLOW_HOSTS),--allow-host "$(host)") $(if $(strip $(WEB_TRUSTED_PROXIES)),$(foreach proxy,$(WEB_TRUSTED_PROXIES),--trusted-proxy "$(proxy)"),--no-trusted-proxy) --$(lastword $(subst _, ,$@))
