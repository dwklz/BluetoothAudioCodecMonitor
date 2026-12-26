"""Build the portable Windows application with PyInstaller.

Usage:
    python build.py

Outputs:
    dist/BluetoothAudioCodecMonitor/BluetoothAudioCodecMonitor.exe
    dist/BluetoothAudioCodecMonitor-portable-win-x64.zip
    dist/SHA256SUMS.txt
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
APP_NAME = "BluetoothAudioCodecMonitor"
DIST = os.path.join(ROOT, "dist")
APP_DIR = os.path.join(DIST, APP_NAME)
ARCHIVE = os.path.join(DIST, f"{APP_NAME}-portable-win-x64.zip")
ICON = os.path.join(ROOT, "assets", "app.ico")


def run_build(work_dir: str) -> None:
    work_path = os.path.join(work_dir, "work")
    spec_path = os.path.join(work_dir, "spec")
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--windowed",
        "--name", APP_NAME,
        "--distpath", DIST,
        "--workpath", work_path,
        "--specpath", spec_path,
        "--icon", ICON,
        "--add-data", f"{ICON};assets",
        "--collect-all", "pycaw",
        "--collect-all", "comtypes",
        "--hidden-import", "winsound",
        "--hidden-import", "winreg",
        os.path.join(ROOT, "app.py"),
    ]
    subprocess.run(cmd, cwd=ROOT, check=True)


def copy_docs() -> None:
    for name in ("README.md", "LICENSE"):
        shutil.copy2(os.path.join(ROOT, name), os.path.join(APP_DIR, name))
    src = os.path.join(ROOT, "docs", "screenshots")
    dst = os.path.join(APP_DIR, "docs", "screenshots")
    if os.path.isdir(src):
        shutil.copytree(src, dst, dirs_exist_ok=True)


def make_zip() -> str:
    if os.path.exists(ARCHIVE):
        os.remove(ARCHIVE)
    with zipfile.ZipFile(ARCHIVE, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for folder, _, files in os.walk(APP_DIR):
            for name in sorted(files):
                full = os.path.join(folder, name)
                zf.write(full, os.path.relpath(full, DIST))
    return ARCHIVE


def sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    if os.name != "nt":
        print("This build script targets Windows.")
        return 1
    os.chdir(ROOT)
    work_dir = tempfile.mkdtemp(prefix="btac-build-")
    try:
        run_build(work_dir)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    copy_docs()
    archive = make_zip()
    exe = os.path.join(APP_DIR, f"{APP_NAME}.exe")
    checksums = os.path.join(DIST, "SHA256SUMS.txt")
    with open(checksums, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(f"{sha256(archive)}  {os.path.basename(archive)}\n")
    print("EXE:", exe, os.path.getsize(exe) if os.path.exists(exe) else "MISSING")
    print("ZIP:", archive, round(os.path.getsize(archive) / (1024 * 1024), 1), "MiB")
    print("SHA256:", sha256(archive))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
