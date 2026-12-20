"""Local schedule. Only signed release metadata can authorize installation."""
import hashlib
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import urlopen
from zipfile import ZipFile

from PyQt5.QtCore import QLockFile, QObject, QTimer, pyqtSignal
from build_info import PUBLIC_KEY, VERSION

SITE = "https://bcmojang.github.io/RandomNamePicker/"
REPO = "BCMOJANG/RandomNamePicker"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
EXE = Path(sys.executable)
ROOT = EXE.parent
DAY = 86400


def version(value):
    if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", value):
        raise ValueError("Invalid version")
    parts = tuple(map(int, value.split(".")))
    return parts + (0,) * (3 - len(parts))


def read(url):
    with urlopen(url, timeout=10) as response:
        return response.read(256 * 1024)


def latest():
    if PUBLIC_KEY:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(PUBLIC_KEY))
    try:
        data = read(SITE + "update.json")
        if PUBLIC_KEY:
            key.verify(read(SITE + "update.json.sig"), data)
        info = json.loads(data)
        version(info["version"])
        return info
    except Exception:
        tag = json.loads(read(API))["tag_name"].removeprefix("v")
        version(tag)
        if not PUBLIC_KEY or version(tag) <= version(VERSION):
            return {"version": tag}
        url = f"https://github.com/{REPO}/releases/download/v{tag}/update.json"
        data = read(url)
        key.verify(read(url + ".sig"), data)
        info = json.loads(data)
        if info["version"] != tag:
            raise ValueError("Release mismatch")
        return info


def download(info, filename, path):
    meta = info["files"][filename]
    size = meta["size"]
    if not 0 < size <= 256 * 1024**2:
        raise ValueError("Invalid package size")
    suffix = f'v{info["version"]}/{filename}'
    for base in (SITE + "downloads/", f"https://github.com/{REPO}/releases/download/"):
        digest = hashlib.sha256()
        try:
            with urlopen(base + suffix, timeout=30) as stream, path.open("wb") as out:
                while chunk := stream.read(256 * 1024):
                    if out.tell() + len(chunk) > size:
                        raise ValueError("Oversized package")
                    digest.update(chunk)
                    out.write(chunk)
            if path.stat().st_size == size and digest.hexdigest() == meta["sha256"]:
                return
        except OSError:
            continue
    raise ValueError("Download or checksum failed")


def unpack(path, folder):
    with ZipFile(path) as archive:
        if sum(i.file_size for i in archive.infolist()) > 768 * 1024**2:
            raise ValueError("Oversized archive")
        for name in archive.namelist():
            if (not name.startswith("_internal/") and name != "随机点名_onedir.exe"
                    or ".." in name.split("/") or ":" in name or "\\" in name):
                raise ValueError("Unexpected package path")
        archive.extractall(folder)
    return folder / "随机点名_onedir.exe"


def launch(exe, *args):
    return subprocess.Popen([str(exe), *args], cwd=exe.parent,
                            env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"))


def stage(info):
    if Path(sys._MEIPASS).resolve() != (ROOT / "_internal").resolve():
        raise ValueError("Unsupported layout")
    arch = "x64" if sys.maxsize > 2**32 else "x86"
    filename = f"RandomNamePicker-{arch}-folder.zip"
    temp = Path(tempfile.mkdtemp(prefix=".picker-", dir=ROOT))
    try:
        package = temp / filename
        download(info, filename, package)
        helper = unpack(package, temp)
        package.unlink()
        if not (temp / "_internal").is_dir():
            raise ValueError("Incomplete package")
        with helper.open("rb") as f:
            f.seek(60)
            f.seek(int.from_bytes(f.read(4), "little"))
            if f.read(6) != b"PE\0\0" + (b"\x64\x86" if arch == "x64" else b"\x4c\x01"):
                raise ValueError("Wrong architecture")
        return helper
    except Exception:
        shutil.rmtree(temp, ignore_errors=True)
        raise


def move(source, target):
    for _ in range(60):
        try:
            source.replace(target)
            return
        except PermissionError:
            time.sleep(.25)
    source.replace(target)


def install(name):
    """Run from the staged package, outside the installed runtime."""
    if not ROOT.name.startswith(".picker-") or Path(name).name != name or not name.lower().endswith(".exe"):
        return 1
    target = ROOT.parent / name
    backup = ROOT / "backup"
    backup.mkdir()
    runtime = ROOT / "_internal"
    files = [(EXE, target), (runtime, target.parent / "_internal")]
    saved = []
    try:
        # Prepare both replacements before moving any installed file.
        shutil.copytree(runtime, ROOT / "new-runtime")
        shutil.copy2(EXE, ROOT / "new-exe")
        for src, dest in files:
            old = backup / dest.name
            move(dest, old)
            saved.append((old, dest))
            move(ROOT / ("new-runtime" if src == runtime else "new-exe"), dest)
        child = launch(target, "--update-test")
        try:
            if child.wait(timeout=60):
                raise RuntimeError("Startup failed")
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            raise
        launch(target)
    except Exception:
        for old, dest in reversed(saved):
            if dest.exists():
                move(dest, ROOT / ("failed-" + dest.name))
            move(old, dest)
        launch(target)
        return 1
    (ROOT / ".complete").touch()
    return 0


def cleanup():
    for marker in ROOT.glob(".picker-*/.complete"):
        if time.time() - marker.stat().st_mtime > 3 * DAY:
            shutil.rmtree(marker.parent, ignore_errors=True)


class Updates(QObject):
    status = pyqtSignal(str)
    completed = pyqtSignal(str, object)

    def __init__(self, window, startup):
        super().__init__(window)
        self.window = window
        self.busy = False
        self.failures = 0
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.check)
        self.completed.connect(self.finish)
        self.frozen = bool(getattr(sys, "frozen", False) and sys.platform == "win32")
        self.stamp = ROOT / ".picker-check"
        self.lock = QLockFile(str(ROOT / ".picker-update.lock"))
        if self.frozen and PUBLIC_KEY:
            delay = (600 if startup else 120) + random.randint(0, 60)
            if self.stamp.exists():
                delay = max(delay, min(DAY, self.stamp.stat().st_mtime + DAY - time.time()))
            self.timer.start(int(delay * 1000))

    def manual(self):
        self.status.emit("正在检查…")
        self.check()

    def check(self):
        if self.busy:
            return
        if self.frozen and PUBLIC_KEY and not self.lock.tryLock(0):
            self.status.emit("暂时无法更新")
            self.timer.start(3600000)
            return
        self.busy = True
        threading.Thread(target=self.worker, daemon=True).start()

    def worker(self):
        try:
            if self.frozen and PUBLIC_KEY:
                cleanup()
            info = latest()
            helper = None
            result = "已是最新版本"
            if version(info["version"]) > version(VERSION):
                result = "发现新版 " + info["version"]
                if self.frozen and PUBLIC_KEY:
                    helper = stage(info)
            self.completed.emit(result, helper)
        except Exception:
            self.completed.emit("检查失败，重试", None)

    def finish(self, result, helper):
        self.status.emit(result)
        self.busy = False
        if not self.frozen or not PUBLIC_KEY:
            return
        if not helper:
            self.lock.unlock()
        if result.startswith("检查失败"):
            self.timer.start((5, 15, 30, 60)[min(self.failures, 3)] * 60000)
            self.failures += 1
            return
        self.failures = 0
        self.timer.start(DAY * 1000)
        try:
            self.stamp.touch()
        except OSError:
            pass
        if helper:
            self.busy = True
            self.apply(helper)

    def apply(self, helper):
        if self.window.animation_running or (self.window.name_dialog and self.window.name_dialog.isVisible()):
            QTimer.singleShot(1000, lambda: self.apply(helper))
            return
        try:
            launch(helper, "--install-update", EXE.name)
        except OSError:
            self.busy = False
            self.lock.unlock()
            self.status.emit("安装失败，重试")
            return
        self.window.close_program()
