# LVGL backend reference

`PUI.lvgl` drives [LVGL](https://lvgl.io) 9.6 through cffi: in a desktop window
(SDL2 or X11), on small SPI/I2C displays of a Raspberry Pi, or headlessly for tests.
For shared component APIs, see the [Components Reference](https://buganini.github.io/PUI/doc/Reference.html);
missing features are tracked in [LVGL progress](https://github.com/buganini/PUI/blob/main/notes/lvgl-progress.md).

## Builds

LVGL is not a pip extra: its native extension is built from a source checkout.
Each build contains one display driver family, plus `headless`, and is written to
`PUI/lvgl/` as `liblvgl_<build>.<python-extension-suffix>`, so several builds can
sit side by side.

| Command | Module | Drivers | Needs |
| --- | --- | --- | --- |
| `make build_lvgl_sdl2` | `liblvgl_sdl2` | `sdl2`, `headless` | SDL2 development files |
| `make build_lvgl_x11` | `liblvgl_x11` | `x11`, `headless` | libX11 development files |
| `make build_lvgl_spi` | `liblvgl_spi` | `ili9341`, `st7789`, `sh1106`, `headless` | Linux (spidev and i2c-dev headers) |
| `make build_lvgl_spi_pi_zero_w` | `liblvgl_spi` for ARMv6, 32-bit Raspberry Pi OS | as `spi` | clang, ld.lld |
| `make build_lvgl_spi_pi_zero_2w` | `liblvgl_spi` for 64-bit Raspberry Pi OS | as `spi` | clang, ld.lld |

Every build needs a C compiler, CMake 3.13 or newer, git, pkg-config, and `cffi`
and `setuptools` in the Python that runs the build (`LVGL_PYTHON`, default
`env/bin/python`). The first build clones LVGL 9.6.0 into `lvgl-9.6.0/`
(`LVGL_PATH` points elsewhere).

```shell
# macOS
brew install cmake pkg-config sdl2
env/bin/pip install cffi setuptools
make build_lvgl_sdl2

# Debian, Ubuntu, Raspberry Pi OS
sudo apt install build-essential cmake git pkg-config python3-dev python3-venv libsdl2-dev libx11-dev
python3 -m venv env && env/bin/pip install cffi setuptools
make build_lvgl_sdl2 build_lvgl_x11    # desktop
make build_lvgl_spi                    # displays on a Pi; no SDL2 or X11 needed
```

`make lvgl_sdl2` and `make lvgl_x11` build and open the cookbook; `make lvgl_test`
runs the LVGL checks.

### Cross-compiling for a Raspberry Pi

The `build_lvgl_spi_pi_zero_w` and `build_lvgl_spi_pi_zero_2w` targets build the
spi build on another machine, without emulation, using clang and ld.lld
(`brew install llvm lld` on macOS; `PI_CLANG`, `PI_LLD`, `PI_AR`, `PI_RANLIB`
override the tools).

- They download a sysroot of headers and libraries from the Raspberry Pi OS package
  archive into `build-lvgl-sysroot/`: Raspbian for the Zero W, since Debian's armhf
  targets ARMv7 and would crash on its ARMv6 CPU, and Debian arm64 for the Zero 2 W.
  Packages are fetched over HTTPS and checked against the archive's InRelease
  checksums; the InRelease signature is not verified.
- The release follows the Raspberry Pi OS that Raspberry Pi Imager currently offers,
  so the module matches its Python (trixie: Python 3.13). `PI_OS_SUITE=bookworm`
  targets an older release.
- The Zero W module runs on any Pi with 32-bit Raspberry Pi OS; the Zero 2 W module
  on any with 64-bit Raspberry Pi OS.

The result, for example `PUI/lvgl/liblvgl_spi.cpython-313-arm-linux-gnueabihf.so`,
loads only on the Pi, so a checkout can hold it next to the desktop builds. Copy
the checkout to the Pi and install `cffi` there (`pip install cffi` or
`sudo apt install python3-cffi`).

## Choosing the display

The display is a driver string, `name#key=value#...`, for example `x11`,
`sdl2#width=800#height=480` or `sh1106#bus=i2c#rotate=180`. Set it with
`PUI.lvgl.setDriver()` before using the backend's names:

```python
import PUI.lvgl
PUI.lvgl.setDriver("sh1106#bus=spi4#dc=24#reset=25#rotate=0")
from PUI.lvgl import *
```

Importing `PUI.lvgl` loads no native build yet. The first use of a name from it,
including `from PUI.lvgl import *`, loads the build that contains the driver. The
driver is taken from, in order:

1. `PUI.lvgl.setDriver(driver)`;
2. the `PUI_LVGL_DRIVER` environment variable;
3. the default of the loaded build (`sdl2`, `x11` or `ili9341`).

Without a driver, the first available build in the order sdl2, x11, spi is
loaded. `PUI_LVGL_LIB=x11` (or `liblvgl_x11`) loads a build by name instead.
Builds the running Python cannot load, such as a Raspberry Pi module on a desktop,
are ignored.

A process loads one build. Calling `setDriver()` after that is allowed only for a
driver in the loaded build; otherwise it raises `RuntimeError`.

```shell
PUI_LVGL_DRIVER=x11 python -m PUI.cookbook lvgl
PUI_LVGL_DRIVER='sdl2#width=800#height=480' python app.py
```

## Drivers

Unknown keys are ignored. Boolean values accept `1`, `true` or `yes`. Every
driver accepts:

| Key | Default | Meaning |
| --- | --- | --- |
| `theme` | `mono` on ili9341, st7789 and sh1106; `default` on sdl2, x11 and headless | `default`: LVGL's default theme; `mono`: black and white, lit text on a dark background |
| `font_size` (or `fontSize`) | 8 on sh1106, else Montserrat 14 | Default text size in pixels: the closest Unscii pixel font (8 or 16) with the `mono` theme, else the closest Montserrat (8–48) |
| `font` | `unscii` with `mono`, else `montserrat` | Font family for `font_size`: `unscii` (8, 16) or `montserrat` (8–48). Montserrat is proportional, so more text fits a line, but its anti-aliased strokes can break up at 1 bit. `tom_thumb` is the Tom Thumb 3x5 pixel font (Latin-1, one size: 6 px lines, 4 px per character, so 32 characters and 10 rows fit 128x64); `font_size` is ignored; `PUI_FONT_TOM_THUMB 0` in `csrc/lv_conf.h` leaves it out of the build. A path (containing `/` or ending in `.bin`) loads an LVGL binary font file at start-up, so an app can bring its own font without rebuilding PUI; if it cannot be loaded, a warning is printed and the family default is used |

The outer padding of top-level layouts, 11 px with Montserrat 14, scales with the
default font, so a 128x64 panel with the 8 px font keeps more room for content.

### sdl2, x11

Desktop windows. `width` and `height` set the display size; without them it takes
the first Window's size, or 800x600.

### headless

Renders without a window, for tests and snapshots; `width` and `height` default to
800x600. See [Testing](#testing).

### ili9341, st7789

SPI TFT LCDs over `/dev/spidev<spi_bus>.<spi_device>`. **Not tested on hardware.**
LVGL renders RGB565 in the panel's byte order into a buffer of a tenth of the
screen; rotation sets the controller's scan direction (MADCTL), and transfers
are split into 4096-byte chunks, spidev's default limit. ILI9341 starts mirrored
in X with BGR colour order and ST7789 with inversion on, as most modules need.

| Key | Default | Meaning |
| --- | --- | --- |
| `width`, `height` | 240x320 | Panel size in its native (portrait) orientation; ST7789 modules also come as 240x240, 135x240 or 170x320 |
| `rotation` (or `rotate`) | 0 | 0, 90, 180 or 270, clockwise |
| `spi_bus`, `spi_device` | 0, 0 | spidev device |
| `baudrate` | 24000000 | SPI clock in Hz |
| `dc` | — | D/C GPIO |
| `reset` | — | Active-low reset GPIO, pulsed at start |
| `backlight` | — | Backlight GPIO, on while running |

For example, a 240x320 module on `spi0` with CS on CE0 (GPIO 8), D/C on GPIO 25,
reset on GPIO 24 and the backlight on GPIO 9, in landscape:

```text
ili9341#width=240#height=320#rotate=90#dc=25#reset=24#backlight=9
st7789#width=240#height=320#rotate=90#dc=25#reset=24#backlight=9
```

Colours come from the theme (`mono` by default).


### sh1106

SH1106 monochrome OLEDs. Tested on a Raspberry Pi Zero 2 W with the Waveshare
1.3inch OLED HAT over 4-wire SPI; 3-wire SPI and I2C are not tested on hardware.
LVGL renders in 1-bit colour,
so pixels brighter than mid-grey are lit; only changed columns are sent. The `mono`
theme and 8 px Unscii font are the defaults: anti-aliased Montserrat text breaks
up at 1 bit. With the 8 px font a 128x64 panel fits about 14 characters per row
and, depending on layout gaps, 4 to 6 rows; with `font=tom_thumb`, 32 characters.

| Key | Default | Meaning |
| --- | --- | --- |
| `bus` | `spi4` with `dc`, else `spi3` | `spi4`: SPI with a D/C GPIO; `spi3`: 9-bit SPI words without one; `i2c` |
| `width`, `height` | 128x64 | `width` up to 132, `height` a multiple of 8 up to 64 |
| `rotation` (or `rotate`) | 0 | 0, 90, 180 or 270, clockwise |
| `spi_bus`, `spi_device` | 0, 0 | spidev device for `spi4`/`spi3` |
| `baudrate` | 4000000 | SPI clock in Hz |
| `dc` | — | D/C GPIO for `spi4` |
| `reset` | — | Active-low reset GPIO, pulsed at start |
| `i2c_bus`, `address` | 1, 0x3C | `/dev/i2c-<i2c_bus>` and the 7-bit address for `i2c` |

The Waveshare 1.3inch OLED HAT uses 4-wire SPI on CE0 with D/C on GPIO 24 and
reset on GPIO 25: `sh1106#bus=spi4#spi_bus=0#spi_device=0#dc=24#reset=25#rotate=0#theme=mono#font_size=8`.
[lvgl_sh1106.py](../examples/lvgl_sh1106.py) shows it.

### Raspberry Pi setup

- Enable SPI, and I2C for I2C modules, with `sudo raspi-config`; the user running
  the application needs the `spi`, `i2c` and `gpio` groups.
- GPIO pins (`dc`, `reset`, `backlight`) are BCM numbers, driven through
  `/sys/class/gpio`. Since kernel 6.6 the Pi's sysfs numbers start at the gpiochip
  base (512, or 571 on a Pi 5); the base is added automatically, and a pin at or
  above it is used as a sysfs number unchanged.

## Text and fonts

Text uses LVGL's bundled Montserrat bitmap fonts, with fallbacks for a few symbols
(× · – →); bold exists only at 14 and 28 px. The Unscii 8 and 16 px pixel fonts
serve the `mono` theme; `font_size` in the driver string picks the default size,
`font=montserrat`, `font=unscii` or `font=tom_thumb` (Tom Thumb 3x5 by Robey
Pointer, MIT licence) its family,
and a widget's `fontSize` style picks a Montserrat size.

`font=<path>` loads a binary font file (LVGL's format, read by `lv_binfont_create`)
as the theme font. `lv_font_conv --format bin` makes one from TTF/OTF/WOFF, with
just the characters needed (`--symbols` or `--range`), which suits large scripts
such as Chinese. `csrc/fonts/bdf_to_lvgl.py font.bdf font.bin` converts a BDF
pixel font; Tom Thumb as a file renders exactly like the built-in one.
`lib.pui_lvgl_font()` (from `PUI.lvgl.base`) returns the theme font, for
measuring text with `lv_text_get_size`. The display, and so the font, exists only
after the first `content()`: an app that measures text there should redraw once
the display is up. There is no input method (IME), so
text needing composition, such as Chinese or Japanese, cannot be typed.

### Fonts in the build

The built-in fonts are compiled into the native module; choosing them takes a
rebuild (`make build_lvgl_*`), unlike a `font=<path>` file.

- `csrc/lv_conf.h`: LVGL's own fonts, `LV_FONT_UNSCII_8`/`_16` and
  `LV_FONT_MONTSERRAT_8` to `_48` (even sizes), all 1 by default, and PUI's
  `PUI_FONT_TOM_THUMB`.
- `csrc/fonts.cmake`: PUI's own font sources in `csrc/fonts/`: the symbol
  fallbacks patched into Montserrat 14 and 28, bold Montserrat 14 and 28, and
  Tom Thumb (`pui_font_tom_thumb.c`, generated from `tom-thumb.bdf` by
  `bdf_to_lvgl.py`).

Montserrat 8–48 is most of the fonts' size; a build for a small device can keep
just the sizes it uses. Turning off an LVGL font also needs its references removed:
the `extern lv_font_t` line in `PUI/lvgl/build_lvgl_cffi.py` (the module would no
longer link), and in `csrc/pui_lvgl.c` the `font_for_size()` table, which serves
`font_size` and the `fontSize` style. Turning off Tom Thumb needs nothing else:
the name then stands for the default font.

To compile in another font, generate a C source (`lv_font_conv --format lvgl`, or
`bdf_to_lvgl.py font.bdf <c_name> > font.c` for BDF), add it to `fonts.cmake`,
declare it with `LV_FONT_DECLARE` in `csrc/pui_lvgl.h` and as `extern lv_font_t`
in `build_lvgl_cffi.py`, and give it a `font` value in `apply_theme()` in
`csrc/pui_lvgl.c`.

## Testing

`PUI.lvgl.testing` renders an Application with the `headless` driver and saves
PNG snapshots (`settle`, `snapshot_rgb`, `save_png`) and simulates input (`find`,
`click`, `tap`, `tap_node`, `hover`, `drag`, `type_text`). Select the driver before using
the backend:

```python
import os
os.environ['PUI_LVGL_DRIVER'] = 'headless#width=1024#height=768'
```

`make lvgl_test` runs the headless interaction tests, opens and closes real SDL2
and X11 windows (X11 on a private Xvfb, skipped when unavailable), checks the
SH1106, ILI9341 and ST7789 drivers against fake buses (`tests/lvgl_panels.py`), and renders every cookbook page to PNG.
