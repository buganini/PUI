"""Build and run the panel drivers against fake buses.

    PYTHONPATH=. env/bin/python tests/lvgl_panels.py

Links each tests/lvgl_panels/*_bus.c with the static LVGL library of an
existing build (build-lvgl-sdl2 or build-lvgl-x11); skipped without one or
without a C compiler. Off Linux, stub headers stand in for spidev and i2c-dev.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / 'tests' / 'lvgl_panels'
BUILDS = {'sdl2': 'sdl2', 'x11': 'x11'}  # build directory -> pkg-config package


def library():
    for build, package in BUILDS.items():
        path = ROOT / f'build-lvgl-{build}' / 'lvgl' / 'liblvgl.a'
        if path.exists():
            return path, package
    return None, None


def pkg_config(*args):
    try:
        return subprocess.check_output(['pkg-config', *args], text=True).split()
    except (OSError, subprocess.CalledProcessError):
        return []


class FakeBus(unittest.TestCase):
    def run_fake(self, source):
        lib, package = library()
        compiler = shutil.which(os.environ.get('CC', 'cc'))
        if lib is None or compiler is None:
            self.skipTest('needs a C compiler and build-lvgl-sdl2 or build-lvgl-x11')
        stub = [] if sys.platform.startswith('linux') else ['-I', str(HERE / 'stub')]
        with tempfile.TemporaryDirectory() as tmp:
            binary = os.path.join(tmp, 'bus')
            build = subprocess.run(
                [compiler, '-O1', '-Wall', '-Wno-#warnings', *stub,
                 '-I', str(ROOT / 'csrc'), '-I', str(ROOT / 'lvgl-9.6.0'),
                 f'-DLV_CONF_PATH="{ROOT / "csrc" / "lv_conf.h"}"', '-DPUI_DRV_SPI=1',
                 str(HERE / source), str(lib), *pkg_config('--libs', package), '-lm', '-o', binary],
                capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr[-4000:])
            run = subprocess.run([binary], capture_output=True, text=True, timeout=120)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn('all ok', run.stdout)

    def test_sh1106(self):
        self.run_fake('sh1106_bus.c')

    def test_ili9341_st7789(self):
        self.run_fake('lcd_bus.c')


THEME_CHECK = """
import PUI.lvgl
PUI.lvgl.setDriver('headless#width=128#height=64#theme=mono#font_size=8')
from PUI.lvgl import *
from PUI.lvgl.base import lib
from PUI.lvgl.testing import settle, snapshot_rgb
class App(Application):
    def content(self):
        with Window():
            Label('x')
app = App(); app.redraw(); settle(app)
w, h, rows = snapshot_rgb()
print(lib.lv_obj_get_style_bg_opa(lib.lv_layer_top(), 0),
      lib.lv_obj_get_style_bg_opa(lib.lv_screen_active(), 0),
      max(rows[h - 1][-3:]))  # bottom-right pixel, away from the text
"""


class Theme(unittest.TestCase):
    def test_mono_theme_leaves_top_layer_transparent(self):
        """A theme set after the display exists restyles the screen only; an
        opaque top layer would hide everything on the panel."""
        run = subprocess.run([sys.executable, '-c', THEME_CHECK], capture_output=True, text=True,
                             cwd=ROOT, env=dict(os.environ, PYTHONPATH=str(ROOT)), timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr[-4000:])
        top_opa, screen_opa, corner = map(int, run.stdout.split())
        self.assertEqual(top_opa, 0)
        self.assertEqual(screen_opa, 255)
        self.assertEqual(corner, 0)  # mono: dark background

    def test_font_family(self):
        """font= picks the family of the theme's font: Unscii by default with
        the mono theme, Montserrat or Tom Thumb on request."""
        check = """
import sys, PUI.lvgl
PUI.lvgl.setDriver('headless#width=128#height=64#theme=mono' + sys.argv[1])
from PUI.lvgl import *
from PUI.lvgl.base import ffi, lib
class App(Application):
    def content(self):
        with Window():
            Label('x')
app = App(); app.sync()
font = lib.lv_obj_get_style_text_font(app.children[0].children[0].ui, 0)
w = ffi.new('lv_point_t *')
lib.lv_text_get_size(w, b'Hello', font, 0, 0, 1 << 20, 0)
print(font == ffi.addressof(lib, 'lv_font_montserrat_8'), font.line_height, w.x)
"""
        results = {}
        for keys in ('#font_size=8', '#font=montserrat#font_size=8', '#font=unscii#font_size=8', '#font=tom_thumb'):
            run = subprocess.run([sys.executable, '-c', check, keys], capture_output=True, text=True,
                                 cwd=ROOT, env=dict(os.environ, PYTHONPATH=str(ROOT)), timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr[-4000:])
            results[keys] = run.stdout.split()
        self.assertEqual(results['#font_size=8'][:2], ['False', '9'])  # Unscii 8
        self.assertEqual(results['#font=montserrat#font_size=8'][:2], ['True', '10'])
        self.assertEqual(results['#font=unscii#font_size=8'][:2], ['False', '9'])
        self.assertEqual(results['#font=tom_thumb'], ['False', '6', '20'])  # 4 px per character


if __name__ == '__main__':
    unittest.main()
