"""Select the compiled LVGL extension for the requested display driver.

Each build is named after its drivers (liblvgl_sdl2, liblvgl_x11,
liblvgl_spi, ...). The driver ("name#key=value#...") comes from
PUI.lvgl.setDriver(), else PUI_LVGL_DRIVER; PUI_LVGL_LIB names a build
explicitly. Every build also provides the "headless" driver.

The build is loaded on first use of ffi, lib or the attributes below, so the
driver can be chosen after importing PUI.lvgl and before using its widgets.
"""
from __future__ import annotations
import importlib
import importlib.machinery
import os
import re

_SPI_PANELS = {'ili9341', 'st7789', 'sh1106'}
_PREFERENCE = ('sdl2', 'x11', 'spi')


def _builds():
    """Builds this interpreter can load; a checkout may also hold builds for
    other platforms or Python versions, e.g. one made for a Raspberry Pi."""
    here = os.path.dirname(os.path.abspath(__file__))
    suffixes = importlib.machinery.EXTENSION_SUFFIXES
    names = set()
    for filename in os.listdir(here):
        suffix = next((s for s in suffixes if filename.endswith(s)), None)
        if suffix and re.fullmatch(r'liblvgl_[a-z0-9_]+', filename[:-len(suffix)]):
            names.add(filename[:-len(suffix)])
    return names


def _drivers(build):
    tokens = set(build[len('liblvgl_'):].split('_'))
    supported = {'headless'} | tokens
    if 'spi' in tokens:
        supported |= _SPI_PANELS
    return tokens, supported


def _rank(build):
    tokens, _ = _drivers(build)
    return min((_PREFERENCE.index(t) for t in tokens if t in _PREFERENCE), default=len(_PREFERENCE)), build


_LOADED = ('ffi', 'lib', 'build', 'supported_drivers', 'default_driver')
_driver = None


def _name(driver):
    return driver.split('#', 1)[0].strip().lower()


def _requested():
    return _driver or os.environ.get('PUI_LVGL_DRIVER') or ''


def set_driver(driver):
    global _driver
    if 'build' in globals() and _name(driver) not in supported_drivers:
        raise RuntimeError(
            f"LVGL build {build} is already loaded and has no '{_name(driver)}' driver "
            f"(supports: {', '.join(sorted(supported_drivers))}); "
            "call PUI.lvgl.setDriver() before using PUI.lvgl")
    _driver = driver


def driver():
    """The display driver string Application starts with."""
    return _requested() or __getattr__('default_driver')


def load():
    builds = _builds()
    explicit = os.environ.get('PUI_LVGL_LIB')
    if explicit:
        name = explicit if explicit.startswith('liblvgl_') else 'liblvgl_' + explicit
        candidates = [name]
    else:
        driver = _name(_requested())
        candidates = sorted(builds, key=_rank)
        if driver:
            candidates = [b for b in candidates if driver in _drivers(b)[1]]
    if not candidates:
        raise ImportError(
            "No PUI.lvgl native extension for the requested driver "
            f"(found in {os.path.dirname(os.path.abspath(__file__))}: {', '.join(sorted(builds)) or 'none'}). "
            "Build one with: make build_lvgl_sdl2 / make build_lvgl_x11 / make build_lvgl_spi")
    name = candidates[0]
    module = importlib.import_module('.' + name, __package__)
    tokens, supported = _drivers(name)
    default = next((t for t in _PREFERENCE if t in tokens), 'headless')
    if default == 'spi':
        default = 'ili9341'
    return module.ffi, module.lib, name, supported, default


def __getattr__(name):
    if name not in _LOADED:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    if 'build' not in globals():
        globals().update(zip(_LOADED, load()))
    return globals()[name]
