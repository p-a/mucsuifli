"""Bundle the installed wheel and its native tools into one CLI executable."""

import platform
import shutil
import sys
import sysconfig
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory

import PyInstaller.__main__

from mucsuifli.common import ROOT, tool

NAME = "mucsuifli"
BUILD = Path("build/standalone").resolve()


def notices(bundle):
    folder = bundle / "licenses"
    folder.mkdir(exist_ok=True)
    shutil.copyfile(
        Path(__file__).resolve().parents[1] / "LICENSE", folder / "MUCSUIFLI.txt"
    )
    python = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    if not python.is_file():
        python = Path(sys.base_prefix) / "LICENSE.txt"
    shutil.copyfile(python, folder / "Python.txt")
    for package, filename in (("Pillow", "LICENSE"), ("PyInstaller", "COPYING.txt")):
        files = distribution(package).files
        license_file = next(f for f in files if f.name == filename)
        shutil.copyfile(license_file.locate(), folder / f"{package}.txt")


def build(bundle):
    args = [
        "--clean",
        "--noconfirm",
        "--onefile",
        "--noupx",
        "--name",
        NAME,
        "--distpath",
        str(bundle),
        "--workpath",
        str(BUILD / "work"),
        "--specpath",
        str(BUILD),
        "--exclude-module",
        "tkinter",
        "--add-data",
        f"{ROOT / 'data'}:mucsuifli/data",
        "--add-data",
        f"{ROOT / 'viewer'}:mucsuifli/viewer",
    ]
    for name in ("fit", "refine"):
        args.extend(["--add-binary", f"{tool(name)}:mucsuifli/bin"])
    PyInstaller.__main__.run([*args, str(ROOT / "__main__.py")])
    notices(bundle)

    system = {"darwin": "macos", "win32": "windows", "linux": "linux"}[sys.platform]
    machine = platform.machine().lower()
    arch = {"amd64": "x86_64", "aarch64": "arm64"}.get(machine, machine)
    target = Path("dist/standalone") / f"{NAME}-{system}-{arch}"
    archive = shutil.make_archive(
        str(target), "zip" if system == "windows" else "gztar", bundle
    )
    print(f"Built {archive}")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        build(Path(folder))
