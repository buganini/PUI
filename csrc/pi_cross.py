"""Cross-compile the LVGL spi build (ili9341, st7789, sh1106) for a Raspberry Pi.

    python csrc/pi_cross.py pi_zero_w     # ARMv6, Raspberry Pi OS (32-bit)
    python csrc/pi_cross.py pi_zero_2w    # Raspberry Pi OS (64-bit)

Uses clang and ld.lld (Homebrew's llvm and lld on macOS) with a sysroot made
from the Raspberry Pi OS package archive: Raspbian for 32-bit, whose packages
are rebuilt for ARMv6 (Debian's armhf targets ARMv7), and Debian for 64-bit.
The release follows the Raspberry Pi OS that Raspberry Pi Imager offers, so
the module matches its Python; PI_OS_SUITE (e.g. bookworm) picks another.

Downloads are checked against the archive's InRelease checksums, fetched over
HTTPS. The sysroot is cached in build-lvgl-sysroot/; the module is written
to PUI/lvgl/liblvgl_spi.cpython-3XX-<triple>.so, next to the native builds.
"""
import hashlib
import io
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'build-lvgl-sysroot'
IMAGER_LIST = 'https://downloads.raspberrypi.com/os_list_imagingutility_v4.json'

BOARDS = {
    'pi_zero_w': dict(
        arch='armhf', triple='arm-linux-gnueabihf', imager='Raspberry Pi OS (32-bit)',
        mirror='https://archive.raspbian.org/raspbian', processor='arm',
        flags=['-mcpu=arm1176jzf-s', '-mfpu=vfp', '-mfloat-abi=hard', '-marm']),
    'pi_zero_2w': dict(
        arch='arm64', triple='aarch64-linux-gnu', imager='Raspberry Pi OS (64-bit)',
        mirror='https://deb.debian.org/debian', processor='aarch64',
        flags=['-mcpu=cortex-a53']),
}


def fetch(url):
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


def imager_suite(name):
    """Debian release of the Raspberry Pi OS image that Imager lists as `name`."""
    def walk(items):
        for item in items:
            if item.get('name') == name and item.get('url'):
                return item['url']
            found = walk(item.get('subitems', []))
            if found:
                return found
    url = walk(json.loads(fetch(IMAGER_LIST))['os_list'])
    match = re.search(r'raspios-([a-z]+)-(?:armhf|arm64)', url or '')
    if not match:
        sys.exit(f'Cannot find "{name}" in the Raspberry Pi Imager list; set PI_OS_SUITE')
    return match.group(1)


# ---- package index ----

def parse_packages(text):
    packages, provides = {}, {}
    for stanza in text.split('\n\n'):
        fields, key = {}, None
        for line in stanza.splitlines():
            if line.startswith((' ', '\t')):
                if key:
                    fields[key] += '\n' + line.strip()
            elif ':' in line:
                key, value = line.split(':', 1)
                fields[key] = value.strip()
        name = fields.get('Package')
        if not name:
            continue
        packages[name] = fields
        for virtual in split_relations(fields.get('Provides', '')):
            provides.setdefault(virtual[0], name)
    return packages, provides


def split_relations(value):
    """'a (>= 1) | b, c' -> [['a', 'b'], ['c']], without versions or arch qualifiers."""
    groups = []
    for group in value.split(','):
        names = [re.split(r'[\s(:\[]', alt.strip(), maxsplit=1)[0] for alt in group.split('|')]
        names = [n for n in names if n]
        if names:
            groups.append(names)
    return groups


def load_index(mirror, suite, arch):
    release = fetch(f'{mirror}/dists/{suite}/InRelease').decode()
    sums = {path: digest for digest, path in
            re.findall(r'^ ([0-9a-f]{64}) +\d+ (\S+)$', release.split('SHA256:', 1)[1], re.M)}
    path = f'main/binary-{arch}/Packages.xz'
    data = fetch(f'{mirror}/dists/{suite}/{path}')
    if hashlib.sha256(data).hexdigest() != sums.get(path):
        sys.exit(f'Checksum mismatch for {path}')
    return parse_packages(lzma.decompress(data).decode('utf-8', 'replace'))


# Runtime Python and its stdlib are not needed to build an extension.
SKIP = re.compile(r'^(python3.*|libpython3\.\d+(-stdlib|-minimal)?|libpython3-stdlib|tzdata|media-types|netbase)$')


def resolve(packages, provides, seeds):
    chosen, todo = [], list(seeds)
    while todo:
        name = todo.pop()
        name = name if name in packages else provides.get(name, name)
        if name in chosen or SKIP.match(name):
            continue
        if name not in packages:
            sys.exit(f'Package {name} not found')
        chosen.append(name)
        fields = packages[name]
        for group in split_relations(fields.get('Pre-Depends', '') + ',' + fields.get('Depends', '')):
            pick = next((n for n in group if n in packages or n in provides), group[0])
            todo.append(pick)
    return chosen


def seeds(packages):
    gcc = next(n for g in split_relations(packages['gcc']['Depends']) for n in g if re.fullmatch(r'gcc-\d+', n))
    return ['libc6-dev', 'libpython3-dev', 'lib' + gcc + '-dev']


# ---- .deb extraction ----

def deb_data(blob):
    if not blob.startswith(b'!<arch>\n'):
        raise ValueError('not a .deb')
    offset = 8
    while offset < len(blob):
        header = blob[offset:offset + 60]
        name = header[:16].decode().strip().rstrip('/')
        size = int(header[48:58])
        offset += 60
        if name.startswith('data.tar'):
            return blob[offset:offset + size]
        offset += size + (size & 1)
    raise ValueError('no data.tar in .deb')


MERGED = ('bin', 'sbin', 'lib', 'lib32', 'lib64')


def inside(sysroot, path):
    return os.path.realpath(path).startswith(os.path.realpath(sysroot) + os.sep)


def extract(data, sysroot):
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as tar:
        for member in tar:
            parts = [p for p in member.name.split('/') if p not in ('', '.')]
            if not parts or '..' in parts:
                continue
            if parts[0] in MERGED:
                parts.insert(0, 'usr')
            target = os.path.join(sysroot, *parts)
            if not inside(sysroot, os.path.dirname(target) + os.sep + 'x'):
                continue
            if member.isdir():
                os.makedirs(target, exist_ok=True)
            elif member.issym():
                link = member.linkname
                if link.startswith('/'):  # keep absolute links inside the sysroot
                    link_parts = [p for p in link.split('/') if p]
                    if link_parts and link_parts[0] in MERGED:
                        link_parts.insert(0, 'usr')
                    link = os.path.relpath(os.path.join(sysroot, *link_parts), os.path.dirname(target))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                if os.path.lexists(target):
                    os.remove(target)
                os.symlink(link, target)
            elif member.isfile():
                os.makedirs(os.path.dirname(target), exist_ok=True)
                if os.path.lexists(target):
                    os.remove(target)
                with tar.extractfile(member) as src, open(target, 'wb') as dst:
                    shutil.copyfileobj(src, dst)
            elif member.islnk():
                source = [p for p in member.linkname.split('/') if p not in ('', '.')]
                if source and source[0] in MERGED:
                    source.insert(0, 'usr')
                source = os.path.join(sysroot, *source)
                if os.path.isfile(source) and inside(sysroot, source):
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    shutil.copy2(source, target)


def make_sysroot(board, suite):
    sysroot = CACHE / f'{suite}-{board["arch"]}'
    stamp = sysroot / '.pui-sysroot'
    if stamp.exists():
        return sysroot
    print(f'Building sysroot {sysroot} from {board["mirror"]} ({suite})')
    packages, provides = load_index(board['mirror'], suite, board['arch'])
    names = resolve(packages, provides, seeds(packages))
    if sysroot.exists():
        shutil.rmtree(sysroot)
    (sysroot / 'usr').mkdir(parents=True)
    for d in MERGED:
        (sysroot / d).symlink_to(f'usr/{d}')
    debs = CACHE / 'debs'
    debs.mkdir(parents=True, exist_ok=True)
    for name in sorted(names):
        fields = packages[name]
        path = debs / os.path.basename(fields['Filename'])
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != fields['SHA256']:
            print('  fetch', name, fields['Version'])
            blob = fetch(f'{board["mirror"]}/{fields["Filename"]}')
            if hashlib.sha256(blob).hexdigest() != fields['SHA256']:
                sys.exit(f'Checksum mismatch for {fields["Filename"]}')
            path.write_bytes(blob)
        extract(deb_data(path.read_bytes()), str(sysroot))
    stamp.write_text('\n'.join(sorted(names)) + '\n')
    return sysroot


# ---- toolchain ----

def tool(name, env):
    explicit = os.environ.get(env)
    if explicit:
        return explicit
    dirs = []
    brew = shutil.which('brew')
    if brew:  # Homebrew's llvm and lld are keg-only, possibly versioned (lld@22)
        opt = Path(subprocess.check_output([brew, '--prefix'], text=True).strip()) / 'opt'
        def newest(formula):
            version = re.search(r'@(\d+)$', formula.name)
            return int(version.group(1)) if version else 1 << 30
        for formula in ('llvm', 'lld'):
            for keg in sorted(opt.glob(formula + '*'), key=newest, reverse=True):
                if re.fullmatch(formula + r'(@\d+)?', keg.name):
                    dirs.append(str(keg / 'bin'))
    for d in dirs:
        if os.access(os.path.join(d, name), os.X_OK):
            return os.path.join(d, name)
    found = shutil.which(name)
    if not found:
        sys.exit(f'{name} not found; install LLVM and lld (brew install llvm lld) or set {env}')
    return found


def python_version(sysroot):
    found = sorted(sysroot.glob('usr/include/python3.*/Python.h'))
    if not found:
        sys.exit(f'No Python headers in {sysroot}')
    return found[-1].parent.name  # python3.13


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in BOARDS:
        sys.exit(f'usage: {sys.argv[0]} {"|".join(BOARDS)}')
    name = sys.argv[1]
    board = BOARDS[name]
    suite = os.environ.get('PI_OS_SUITE') or imager_suite(board['imager'])
    sysroot = make_sysroot(board, suite)
    clang = tool('clang', 'PI_CLANG')
    lld = tool('ld.lld', 'PI_LLD')
    py = python_version(sysroot)
    triple = board['triple']
    print(f'{name}: Raspberry Pi OS {suite}, {py}, {triple}')

    cc = [clang, f'--target={triple}', f'--sysroot={sysroot}', f'--ld-path={lld}', *board['flags']]
    build = ROOT / f'build-lvgl-spi-{name}-{suite}'
    build.mkdir(exist_ok=True)
    toolchain = build / 'toolchain.cmake'
    toolchain.write_text(f'''set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR {board["processor"]})
set(CMAKE_SYSROOT "{sysroot}")
set(CMAKE_C_COMPILER "{clang}")
set(CMAKE_CXX_COMPILER "{clang}++")
set(CMAKE_ASM_COMPILER "{clang}")
foreach(lang C CXX ASM)
    set(CMAKE_${{lang}}_COMPILER_TARGET {triple})
    set(CMAKE_${{lang}}_FLAGS_INIT "{" ".join(board["flags"])}")
endforeach()
set(CMAKE_AR "{tool("llvm-ar", "PI_AR")}")
set(CMAKE_RANLIB "{tool("llvm-ranlib", "PI_RANLIB")}")
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
''')
    cmake = os.environ.get('CMAKE', 'cmake')
    lvgl = os.environ.get('LVGL_PATH', str(ROOT / 'lvgl-9.6.0'))
    subprocess.check_call([cmake, '-S', str(ROOT / 'csrc'), '-B', str(build),
                           f'-DCMAKE_TOOLCHAIN_FILE={toolchain}', f'-DPUI_LVGL_SOURCE_DIR={lvgl}',
                           '-DPUI_DRV_SDL2=OFF', '-DPUI_DRV_X11=OFF', '-DPUI_DRV_SPI=ON'])
    subprocess.check_call([cmake, '--build', str(build), '-j', str(os.cpu_count() or 4)])

    tag = py.replace('python', '').replace('.', '')
    env = dict(os.environ, LVGL_PATH=lvgl, PUI_DRV='spi', PUI_LVGL_BUILD_DIR=str(build),
               PUI_LVGL_CROSS_CC=json.dumps(cc),
               PUI_LVGL_CROSS_INCLUDES=os.pathsep.join([
                   str(sysroot / 'usr' / 'include' / py),
                   str(sysroot / 'usr' / 'include' / triple / py)]),
               PUI_LVGL_CROSS_EXT_SUFFIX=f'.cpython-{tag}-{triple}.so')
    subprocess.check_call([sys.executable, str(ROOT / 'PUI' / 'lvgl' / 'build_lvgl_cffi.py')], env=env)


if __name__ == '__main__':
    main()
