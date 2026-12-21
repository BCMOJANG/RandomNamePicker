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


def format_size(count):
    if count >= 1024 ** 2:
        return f"{count / 1024 ** 2:.1f} MB"
    if count >= 1024:
        return f"{count / 1024:.1f} KB"
    return f"{count:.0f} B"


def download(info, filename, path, progress=None):
    meta = info["files"][filename]
    size = meta["size"]
    if not 0 < size <= 256 * 1024**2:
        raise ValueError("Invalid package size")
    suffix = f'v{info["version"]}/{filename}'
    for base in (SITE + "downloads/", f"https://github.com/{REPO}/releases/download/"):
        digest = hashlib.sha256()
        speed = 0.0
        if progress:
            progress(0, 0, size, speed)
        try:
            with urlopen(base + suffix, timeout=30) as stream, path.open("wb") as out:
                last_time, last_size = time.monotonic(), 0
                while chunk := stream.read(64 * 1024):
                    if out.tell() + len(chunk) > size:
                        raise ValueError("Oversized package")
                    digest.update(chunk)
                    out.write(chunk)
                    received = out.tell()
                    now = time.monotonic()
                    elapsed = now - last_time
                    if progress and (elapsed >= .4 or received == size):
                        if elapsed >= .1:
                            speed = (received - last_size) / elapsed
                        progress(min(99, received * 100 // size), received, size, speed)
                        last_time, last_size = now, received
            if path.stat().st_size == size and digest.hexdigest() == meta["sha256"]:
                if progress:
                    progress(100, size, size, speed)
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


def stage(info, progress=None):
    if Path(sys._MEIPASS).resolve() != (ROOT / "_internal").resolve():
        raise ValueError("Unsupported layout")
    arch = "x64" if sys.maxsize > 2**32 else "x86"
    filename = f"RandomNamePicker-{arch}-folder.zip"
    temp = Path(tempfile.mkdtemp(prefix=".picker-", dir=ROOT))
    try:
        package = temp / filename
        download(info, filename, package, progress)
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


def restart(target):
    """Keep the backup until the actual Qt event loop confirms startup."""
    marker = ROOT / ".started"
    child = launch(target, "--updated", ROOT.name)
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if child.poll() is not None:
                raise RuntimeError("New process exited")
            if marker.exists():
                return
            time.sleep(.1)
        raise TimeoutError("Startup not acknowledged")
    except Exception:
        if child.poll() is None:
            child.kill()
            child.wait()
        raise


def acknowledge(folder):
    if re.fullmatch(r"\.picker-[a-z0-9_]+", folder):
        try:
            (ROOT / folder / ".started").touch()
        except OSError:
            return  # The helper will time out and restore the backup.
        threading.Thread(target=cleanup, args=(folder,), daemon=True).start()


def install(name, handshake=False):
    """Run from the staged package, outside the installed runtime."""
    if not ROOT.name.startswith(".picker-") or Path(name).name != name or not name.lower().endswith(".exe"):
        return 1
    target = ROOT.parent / name
    backup = ROOT / "backup"
    released = not handshake  # v1.2.0/1 callers already quit.
    runtime = ROOT / "_internal"
    files = [(EXE, target), (runtime, target.parent / "_internal")]
    saved = []
    try:
        backup.mkdir()
        # Prepare both replacements before moving any installed file.
        shutil.copytree(runtime, ROOT / "new-runtime")
        shutil.copy2(EXE, ROOT / "new-exe")
        if handshake:
            (ROOT / ".ready").touch()
            deadline = time.monotonic() + 120
            while not (ROOT / ".install").exists():
                if time.monotonic() > deadline:
                    return 1
                time.sleep(.1)
            released = True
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
        restart(target)
    except Exception:
        if not released:
            return 1
        for old, dest in reversed(saved):
            if dest.exists():
                move(dest, ROOT / ("failed-" + dest.name))
            move(old, dest)
        launch(target, "--rollback")
        return 1
    (ROOT / ".complete").touch()
    return 0


def cleanup(current=None):
    """Only the installed app can remove the helper after startup commits."""
    if current:
        if not re.fullmatch(r"\.picker-[a-z0-9_]+", current):
            return
        folders = [ROOT / current]
    else:
        folders = [p.parent for p in ROOT.glob(".picker-*/.complete")
                   if re.fullmatch(r"\.picker-[a-z0-9_]+", p.parent.name)]
    for folder in folders:
        marker = folder / ".complete"
        for _ in range(60):
            try:
                if not folder.is_dir() or folder.resolve() != ROOT.resolve() / folder.name:
                    break
                if marker.is_file():
                    # Windows locks the running helper. Keep the completion marker
                    # until all payload files are gone so later starts can retry.
                    (folder / "随机点名_onedir.exe").unlink(missing_ok=True)
                    for name in ("_internal", "backup"):
                        entry = folder / name
                        if entry.is_dir():
                            shutil.rmtree(entry)
                    for name in (".ready", ".install", ".started"):
                        (folder / name).unlink(missing_ok=True)
                    if any(entry != marker for entry in folder.iterdir()):
                        break  # Preserve unexpected files.
                    marker.unlink()
                    folder.rmdir()
                    break
                if not current:
                    break
            except OSError:
                pass
            time.sleep(.25)


class Updates(QObject):
    changed = pyqtSignal()
    progress = pyqtSignal(int, int, int, float)
    completed = pyqtSignal(str, object)

    def __init__(self, window, startup):
        super().__init__(window)
        self.window = window
        self.busy = False
        self.manual_request = False
        self.message = ""
        self.percent = -1
        self.progress.connect(self.on_progress)
        self.failures = 0
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.check)
        self.completed.connect(self.finish)
        self.frozen = bool(getattr(sys, "frozen", False) and sys.platform == "win32")
        self.stamp = ROOT / ".picker-check"
        self.lock = QLockFile(str(ROOT / ".picker-update.lock"))
        if self.frozen and PUBLIC_KEY:
            threading.Thread(target=cleanup, daemon=True).start()
            delay = (600 if startup else 120) + random.randint(0, 60)
            if self.stamp.exists():
                delay = max(delay, min(DAY, self.stamp.stat().st_mtime + DAY - time.time()))
            self.timer.start(int(delay * 1000))

    def show_state(self, message, percent=-1):
        self.message, self.percent = message, percent
        self.changed.emit()

    def on_progress(self, percent, received, total, speed):
        if percent == 100:
            self.show_state("校验通过，正在解压", percent)
            return
        rate = f"{format_size(speed)}/s" if speed else "测速中…"
        self.show_state(f"正在下载  {format_size(received)} / {format_size(total)}  ·  {rate}", percent)

    def manual(self):
        self.check(True)

    def check(self, manual=False):
        if self.busy:
            if manual:
                self.manual_request = True
                self.changed.emit()
            return
        self.manual_request = manual
        if self.frozen and PUBLIC_KEY and not self.lock.tryLock(0):
            self.show_state("暂时无法更新，请稍后重试")
            self.timer.start(3600000)
            return
        self.busy = True
        self.show_state("正在检查更新…")
        threading.Thread(target=self.worker, daemon=True).start()

    def worker(self):
        try:
            info = latest()
            helper = None
            result = "当前是最新版本"
            if version(info["version"]) > version(VERSION):
                result = "发现新版 " + info["version"]
                if self.frozen and PUBLIC_KEY:
                    helper = stage(info, self.progress.emit)
        except Exception:
            result, helper = "", None
        self.completed.emit(result, helper)

    def finish(self, result, helper):
        if helper:
            self.apply(helper)
            return
        if not result:
            self.failed()
            return
        self.busy = False
        self.show_state(result)
        if self.frozen and PUBLIC_KEY:
            self.lock.unlock()
            self.schedule_next()

    def schedule_next(self):
        self.failures = 0
        self.timer.start(DAY * 1000)
        try:
            self.stamp.touch()
        except OSError:
            pass

    def failed(self):
        self.busy = False
        message = "检查失败，请检查网络后重试" if self.percent < 0 else "更新失败，已保留当前版本"
        self.show_state(message)
        if self.lock.isLocked():
            self.lock.unlock()
        if self.frozen and PUBLIC_KEY:
            self.timer.start((5, 15, 30, 60)[min(self.failures, 3)] * 60000)
            self.failures += 1

    def in_use(self):
        dialog = self.window.name_dialog
        return self.window.animation_running or (dialog is not None and dialog.isVisible())

    def apply(self, helper):
        if self.in_use():
            self.show_state("关闭点名结果后继续更新", 100)
            QTimer.singleShot(500, lambda: self.apply(helper))
            return
        self.show_state("正在准备安装…", 100)
        try:
            child = launch(helper, "--install-update", EXE.name, "--handshake")
        except OSError:
            self.failed()
            return
        self.wait_ready(child, helper.parent, time.monotonic() + 60)

    def wait_ready(self, child, folder, deadline):
        if child.poll() is not None:
            self.failed()
        elif time.monotonic() >= deadline:
            child.kill()
            self.failed()
        elif (folder / ".ready").exists():
            self.show_state("下载完成，即将重启", 100)
            QTimer.singleShot(1200, lambda: self.commit_install(child, folder))
        else:
            QTimer.singleShot(100, lambda: self.wait_ready(child, folder, deadline))

    def commit_install(self, child, folder):
        if child.poll() is not None:
            self.failed()
            return
        if self.in_use():
            self.show_state("关闭点名结果后继续更新", 100)
            QTimer.singleShot(500, lambda: self.commit_install(child, folder))
            return
        try:
            (folder / ".install").touch()
        except OSError:
            self.failed()
            return
        self.schedule_next()
        self.window.close_program()
