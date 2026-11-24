"""Build and run the SH1106 driver against a fake bus.

    PYTHONPATH=. env/bin/python tests/lvgl_sh1106.py

Links tests/lvgl_sh1106/sh1106_bus.c with the static LVGL library of an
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
HERE = ROOT / 'tests' / 'lvgl_sh1106'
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


class SH1106Bus(unittest.TestCase):
    def test_fake_bus(self):
        lib, package = library()
        compiler = shutil.which(os.environ.get('CC', 'cc'))
        if lib is None or compiler is None:
            self.skipTest('needs a C compiler and build-lvgl-sdl2 or build-lvgl-x11')
        stub = [] if sys.platform.startswith('linux') else ['-I', str(HERE / 'stub')]
        with tempfile.TemporaryDirectory() as tmp:
            binary = os.path.join(tmp, 'sh1106_bus')
            build = subprocess.run(
                [compiler, '-O1', '-Wall', '-Wno-#warnings', *stub,
                 '-I', str(ROOT / 'csrc'), '-I', str(ROOT / 'lvgl-9.6.0'),
                 f'-DLV_CONF_PATH="{ROOT / "csrc" / "lv_conf.h"}"', '-DPUI_DRV_SPI=1',
                 str(HERE / 'sh1106_bus.c'), str(lib), *pkg_config('--libs', package), '-lm', '-o', binary],
                capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr[-4000:])
            run = subprocess.run([binary], capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn('all ok', run.stdout)


if __name__ == '__main__':
    unittest.main()
