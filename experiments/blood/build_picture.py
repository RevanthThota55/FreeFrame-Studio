"""Build the optional picture comparison library with the project Blood compiler."""

import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WIN = os.name == "nt"
OUT = ROOT / "work" / "blood" / "picture" / ("ff_picture.dll" if WIN else "libff_picture.so")
DEFAULT_CC = ROOT / "envs" / "blood-0.0.27" / "bin" / ("blood.exe" if WIN else "blood")
ZIG = ROOT / "envs" / "blood-native-tools" / "ziglang" / "zig.exe"
EXPORTS = {"picture": ("ff_picture_sad", "ff_picture_rows"), "revision": ("ff_revision_idr", "ff_revision_span"),
           "prepare": ("ff_crop8", "ff_crop16")}


def win_leaf(package, zig, invoke, out):
    """Link Blood's signal-safe C entry without the Windows SDK or Blood runtime."""
    # Use the compiler's own C wrapper. Only the annotation and entry name change.
    manifest = package / "package.blood"
    spec = manifest.read_text(encoding="utf-8")
    symbols = []
    for name, names in EXPORTS.items():
        src = package / f"{name}.blood"
        text = src.read_text(encoding="utf-8")
        for symbol in names:
            old = f'@export("{symbol}")'
            if text.count(old) != 1:
                raise ValueError("Unexpected Blood export declaration")
            text = text.replace(old, f'@c_fn("{symbol}_direct", signal_safe: true)')
            spec = spec.replace(symbol, symbol + "_direct")
            symbols.append(symbol + "_direct")
        src.write_text(text, encoding="utf-8", newline="\n")
    manifest.write_text(spec, encoding="utf-8", newline="\n")
    # Blood 0.0.27 requires an entry point for IR generation. It is never run.
    (package / "main.blood").write_text(
        'namespace picture\npub fn main() -> u8 {\n'
        '    let src: [u16; 1] = [1]\n    let a: [u8; 1] = [0]\n    let b: [u16; 1] = [0]\n'
        '    let x = crop8("a", mut a, 1, 1, 1, 0, 0, 0, 1, 1)\n'
        '    let y = crop16(src, mut b, 1, 1, 1, 0, 0, 0, 1, 1)\n'
        '    (x ^ y ^ sad("a", "b") ^ rows_sad("a", "b", 1, 1, 1, 1) ^ idr("") ^ span("", "", "")).to_u8()\n}\n',
        encoding="utf-8", newline="\n")
    ir = package.parent / "ir"
    invoke("build", "picture.main", "--release", "--emit", "ir", "-o", ir)
    objects = []
    env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(OUT.parent / "zig-global"),
               ZIG_LOCAL_CACHE_DIR=str(package.parent / "zig-local"))
    for shard in ir.glob("*.ll"):
        code = shard.read_text(encoding="utf-8")
        if any(f"define hidden ccc i64 @{name}(" in code for name in symbols):
            obj = shard.with_suffix(".obj")
            subprocess.run([zig, "cc", "-target", "x86_64-windows-msvc", "-nostdlib", "-nostdinc",
                            "-ffreestanding", "-O3", "-march=x86_64_v3", "-ffunction-sections",
                            "-c", shard, "-o", obj], check=True, env=env)
            objects.append(obj)
    subprocess.run([zig, "lld-link", "/DLL", "/noentry", "/nodefaultlib", "/opt:ref",
                    "/machine:x64", *[f"/export:{name}" for name in symbols], f"/out:{out}", *objects],
                   check=True, env=env)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, default=DEFAULT_CC)
    parser.add_argument("--zig", type=Path, default=ZIG)
    parser.add_argument("--standard", action="store_true",
                        help="Use Blood cdylib with an installed native toolchain, including on Windows")
    args = parser.parse_args(argv)
    compiler = args.compiler.resolve()
    if not compiler.is_file():
        parser.error(f"Missing compiler at {compiler}")
    leaf = WIN and not args.standard
    if leaf and (not args.zig.is_file() or platform.machine().lower() not in {"amd64", "x86_64"}):
        parser.error("Windows build requires x86-64-v3 and project-local Zig 0.15.2, or use --standard")
    OUT.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(prefix="ff-picture-") as temp:
        root = Path(temp)
        package = root / "picture"
        package.mkdir()
        for source in (HERE / "picture").glob("*.blood"):
            (package / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        env = dict(os.environ, BLOOD_JOBS="1", BLOOD_CACHE_MAX_GB="1",
                   BLOOD_CACHE_DIR=str(root.parent / "freeframe-blood-0.0.27-cache"))
        version = subprocess.check_output([compiler, "--version"], text=True, cwd=root, env=env)
        if version.split()[:2] != ["blood", "0.0.27"]:
            parser.error(f"Unexpected compiler version {version.strip()}")

        def invoke(*args):
            subprocess.run([compiler, *args], cwd=package, env=env, check=True)

        invoke("check")
        invoke("test", "--engine", "vm")
        invoke("lint")
        output = root / OUT.name
        if leaf:
            win_leaf(package, args.zig.resolve(), invoke, output)
        else:
            invoke("build", "picture", "--release", "--emit", "cdylib", "-o", output)
        # A separate process lets Windows release the DLL before we move it.
        symbol = "ff_picture_sad_direct" if leaf else "ff_picture_sad"
        probe = """import ctypes as c, sys
lib = c.CDLL(sys.argv[1])
fn = getattr(lib, sys.argv[2])
fn.argtypes = [c.c_char_p, c.c_size_t] * 2
fn.restype = c.c_uint64
if fn(b'abc',3,b'cbz',3) != 25 or fn(b'abc',3,b'ab',2) != (1 << 64) - 1:
    raise SystemExit('Blood DLL self-check failed')
rows = getattr(lib, sys.argv[2].replace('_sad', '_rows'))
rows.argtypes = fn.argtypes + [c.c_uint64] * 4
rows.restype = c.c_uint64
if rows(b'axc',3,b'a__b',4,1,2,2,3) != 1:
    raise SystemExit('Blood row-stride self-check failed')
span = getattr(lib, sys.argv[2].replace('picture_sad', 'revision_span'))
span.argtypes = [c.c_char_p,c.c_size_t]*3
span.restype = c.c_uint64
if span(bytes(20),20,b'x'+bytes(19),20,bytes([1,0,0,0,0]),5) != 1:
    raise SystemExit('Blood revision self-check failed')
for name, typ in (('crop8',c.c_uint8),('crop16',c.c_uint16)):
    fn = getattr(lib,sys.argv[2].replace('picture_sad',name))
    fn.argtypes = [c.c_void_p,c.c_size_t]*2 + [c.c_uint64]*8
    fn.restype = c.c_uint64
    buf = (typ*2)()
    if fn((typ*4)(1,2,3,4),4,buf,2,2,2,2,3,0,0,2,1) != 2 or list(buf) != [3,1]:
        raise SystemExit('Blood camera crop self-check failed')
"""
        subprocess.run([sys.executable, "-B", "-c", probe, output, symbol], check=True)
        with tempfile.TemporaryDirectory(dir=OUT.parent) as staged:
            ready = Path(staged) / output.name
            shutil.copyfile(output, ready)
            ready.replace(OUT)
    print(f"Ready: {OUT} ({symbol})")


if __name__ == "__main__":
    main()
