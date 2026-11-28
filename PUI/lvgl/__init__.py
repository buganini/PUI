"""LVGL backend.

Importing PUI.lvgl loads no native build yet: the first use of a name from it
(including ``from PUI.lvgl import *``) does, so the display driver can be
chosen in between::

    import PUI.lvgl
    PUI.lvgl.setDriver("sh1106#bus=spi4#dc=24#reset=25#rotate=0")
    from PUI.lvgl import *
"""
import importlib as _importlib


def setDriver(driver: str) -> None:
    """Choose the display driver, as "name#key=value#...", e.g. "x11" or
    "sdl2#width=800#height=480". Call it before using PUI.lvgl; it takes
    precedence over PUI_LVGL_DRIVER and picks the build that has the driver."""
    _importlib.import_module(__name__ + '.native').set_driver(driver)


def __getattr__(name):
    if name.startswith('_') and name != '__all__':
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    api = _importlib.import_module(__name__ + '._api')
    if name == '__all__':
        return ['setDriver'] + [n for n in dir(api) if not n.startswith('_')]
    try:
        value = getattr(api, name)
    except AttributeError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    globals()[name] = value
    return value
