import hashlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from zipfile import ZipFile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import updater as u


class UpdatesTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.key = Ed25519PrivateKey.generate()
        public = self.key.public_key().public_bytes_raw().hex()
        self.enterContext(patch.object(u, "PUBLIC_KEY", public))

    def test_versions(self):
        self.assertGreater(u.version("1.10.0"), u.version("1.9.9"))
        self.assertEqual(u.version("1.1"), u.version("1.1.0"))
        with self.assertRaises(ValueError):
            u.version("1.2.0-beta")

    def test_signed_pages_first(self):
        data = b'{"version":"2.0.0"}'
        with patch.object(u, "read", side_effect=[data, self.key.sign(data)]) as read:
            self.assertEqual(u.latest()["version"], "2.0.0")
            self.assertEqual(read.call_args_list[0].args[0], u.SITE + "update.json")
            self.assertEqual(read.call_args_list[1].args[0], u.SITE + "update.json.sig")

    def test_fallback_requires_valid_signature(self):
        data = b'{"version":"2.0.0"}'
        for valid in (True, False):
            sig = self.key.sign(data if valid else b"other")
            with patch.object(u, "read", side_effect=[
                    OSError(), b'{"tag_name":"v2.0.0"}', data, sig]):
                if valid:
                    self.assertEqual(u.latest()["version"], "2.0.0")
                else:
                    from cryptography.exceptions import InvalidSignature
                    with self.assertRaises(InvalidSignature):
                        u.latest()

    def test_corrupt_mirror(self):
        path = io.BytesIO()
        info = dict(version="1.2.3", files={"sample": dict(
            size=3, sha256=hashlib.sha256(b"abc").hexdigest())})
        with patch.object(u, "urlopen", side_effect=[io.BytesIO(b"bad"), io.BytesIO(b"abc")]):
            u.download(info, "sample", path)
            self.assertEqual(path.getvalue(), b"abc")
        with patch.object(u, "urlopen", side_effect=lambda *a, **kw: io.BytesIO(b"bad")):
            with self.assertRaises(ValueError):
                u.download(info, "sample", path)

    def test_proxy_order_and_official_fallback(self):
        name = "RandomNamePicker-x64-folder.zip"
        meta = dict(size=3, sha256=hashlib.sha256(b"abc").hexdigest())
        info = dict(version="1.2.5", files={name: meta})
        release = f"https://github.com/{u.REPO}/releases/download/v1.2.5/{name}"
        responses = [TimeoutError(), io.BytesIO(b"oversized"), io.BytesIO(b"a"), io.BytesIO(b"abc")]
        path = io.BytesIO()
        with patch.object(u, "urlopen", side_effect=responses) as fetch:
            u.download(info, name, path)
        self.assertEqual(path.getvalue(), b"abc")
        urls = [call.args[0] for call in fetch.call_args_list]
        self.assertEqual(urls[0], "https://gh-proxy.com/" + release)
        self.assertEqual(urls[:-2], [prefix + release for prefix in u.PACKAGE_PROXIES])
        self.assertEqual(urls[-2:], [u.SITE + "downloads/v1.2.5/" + name, release])

    def test_probe_limits_reads_and_rejects_html(self):
        sample = b"PK\x03\x04" + bytes(u.PROBE_BYTES - 4)
        for data in (sample, b"<html>" + sample, sample[:8]):
            response = io.BytesIO(data)
            response.status = 200
            with patch.object(response, "read", wraps=response.read) as read, \
                    patch.object(u, "urlopen", return_value=response) as fetch:
                rate = u.probe_speed("https://example.org/package.zip", len(sample) * 2)
                self.assertEqual(rate > 0, data == sample)
                read.assert_called_once_with(u.PROBE_BYTES)
                self.assertEqual(fetch.call_args.args[0].get_header("Range"),
                                 f"bytes=0-{u.PROBE_BYTES - 1}")

    def test_ranked_mirrors_and_verified_download(self):
        data = b"Z" * (u.PROBE_BYTES + 1)
        meta = dict(size=len(data), sha256=hashlib.sha256(data).hexdigest())
        info = dict(version="1.2.5", files={"sample": meta})
        sources = list(u.package_sources("1.2.5", "sample"))
        speeds = {sources[0][0]: 10, sources[1][0]: 20}
        with patch.object(u, "probe_speed", return_value=10):
            self.assertEqual(u.ranked_sources("1.2.5", "sample", len(data)), sources)
        with patch.object(u, "probe_speed", side_effect=lambda url, size: speeds[url]), \
                patch.object(u, "urlopen", side_effect=[io.BytesIO(b"x" * len(data)),
                                                       io.BytesIO(data)]) as fetch:
            out = io.BytesIO()
            u.download(info, "sample", out)
            self.assertEqual([c.args[0] for c in fetch.call_args_list],
                             [sources[1][0], sources[0][0]])
            self.assertEqual(out.getvalue(), data)
        with patch.object(u, "probe_speed", side_effect=TimeoutError):
            ranked = u.ranked_sources("1.2.5", "sample", len(data))
            self.assertEqual(ranked, sources[-2:] + sources[:-2])

    def test_interrupted_download_cleanup_respects_lock_and_other_files(self):
        partial = self.root / ".picker-o6d_jgut"
        partial.mkdir()
        name = "RandomNamePicker-x64-folder.zip"
        (partial / name).write_bytes(b"partial")
        protected = self.root / ".picker-njwjzcad"
        protected.mkdir()
        (protected / name).touch()
        (protected / "backup").mkdir()
        custom = self.root / ".picker-lun62tn0"
        custom.mkdir()
        (custom / "names.txt").touch()
        with patch.object(u, "ROOT", self.root):
            lock = u.QLockFile(str(self.root / ".picker-update.lock"))
            self.assertTrue(lock.tryLock(0))
            try:
                u.cleanup_interrupted_downloads()
                self.assertTrue((partial / name).exists())
            finally:
                lock.unlock()
            u.cleanup()
        self.assertFalse(partial.exists())
        self.assertTrue((protected / name).exists())
        self.assertTrue((protected / "backup").is_dir())
        self.assertTrue((custom / "names.txt").exists())

    def test_abrupt_exit_during_download_leaves_no_files(self):
        script = """
import os, sys, tempfile, updater
from pathlib import Path
updater.ROOT = Path(sys.argv[1])
sys._MEIPASS = str(updater.ROOT / "_internal")
tempfile.tempdir = str(updater.ROOT)
def interrupt(info, name, out, progress):
    out.write(b"unfinished")
    out.flush()
    os._exit(23)
updater.download = interrupt
updater.stage({})
"""
        result = subprocess.run([sys.executable, "-c", script, str(self.root)],
                                cwd=Path(u.__file__).parent, timeout=30)
        self.assertEqual(result.returncode, 23)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_stage_verified_zip_from_temporary_handle(self):
        package = io.BytesIO()
        exe = bytearray(70)
        exe[60:64] = (64).to_bytes(4, "little")
        exe[64:] = b"PE\0\0" + (b"\x64\x86" if sys.maxsize > 2**32 else b"\x4c\x01")
        with ZipFile(package, "w") as archive:
            archive.writestr("随机点名_onedir.exe", exe)
            archive.writestr("_internal/test.dll", b"test")
        data = package.getvalue()
        arch = "x64" if sys.maxsize > 2**32 else "x86"
        name = f"RandomNamePicker-{arch}-folder.zip"
        meta = dict(size=len(data), sha256=hashlib.sha256(data).hexdigest())
        with patch.object(u, "ROOT", self.root), \
                patch.object(sys, "_MEIPASS", str(self.root / "_internal"), create=True), \
                patch.object(u, "urlopen", return_value=io.BytesIO(data)):
            helper = u.stage(dict(version="1.2.6", files={name: meta}))
        self.assertEqual(helper.read_bytes(), exe)
        self.assertFalse((helper.parent / name).exists())

    def test_archive_traversal(self):
        path = self.root / "test.zip"
        with ZipFile(path, "w") as z:
            z.writestr("_internal/../names.txt", "unsafe")
        with self.assertRaises(ValueError):
            u.unpack(path, self.root)

    def test_update_and_rollback_preserve_data(self):
        for failed in (True, False):
            temp = self.root / (".picker-" + str(failed))
            temp.mkdir()
            for folder, value in [(self.root, "old"), (temp, "new")]:
                (folder / "_internal").mkdir(exist_ok=True)
                (folder / "_internal/test.dll").write_text(value)
                (folder / "点名.exe").write_text(value)
            (self.root / "names.txt").write_text("keep")
            child = Mock()
            child.wait.return_value = int(failed)
            with patch.multiple(u, ROOT=temp, EXE=temp / "点名.exe",
                                launch=Mock(return_value=child), restart=Mock()):
                self.assertEqual(u.install("点名.exe"), int(failed))
            expected = "old" if failed else "new"
            self.assertEqual((self.root / "点名.exe").read_text(), expected)
            self.assertEqual((self.root / "_internal/test.dll").read_text(), expected)
            self.assertEqual((self.root / "names.txt").read_text(), "keep")

    def test_cleanup_waits_for_commit_and_retries_locked_files(self):
        folder = self.root / ".picker-test"
        (folder / "backup").mkdir(parents=True)
        (folder / "随机点名_onedir.exe").touch()
        (self.root / "names.txt").write_text("keep")
        marker = folder / ".complete"
        def commit(_):
            self.assertTrue((folder / "backup").exists())
            marker.touch()
        with patch.object(u, "ROOT", self.root), patch.object(u.time, "sleep", commit):
            with patch.object(u.shutil, "rmtree", side_effect=PermissionError):
                u.cleanup(folder.name)
            self.assertTrue(marker.exists())
            u.cleanup()
        self.assertFalse(folder.exists())
        self.assertEqual((self.root / "names.txt").read_text(), "keep")

    def test_incomplete_update_keeps_rollback_files(self):
        folder = self.root / ".picker-incomplete"
        (folder / "backup").mkdir(parents=True)
        (folder / ".started").touch()
        with patch.object(u, "ROOT", self.root), patch.object(u.time, "sleep"):
            u.cleanup(folder.name)
            u.cleanup()
        self.assertTrue((folder / "backup").exists())

    def test_progress_only_completes_after_checksum(self):
        self.enterContext(patch.object(u, "ranked_sources",
                                      return_value=list(u.package_sources("1.2.3", "sample"))))
        data = b"x" * (512 * 1024)
        meta = dict(size=len(data), sha256=hashlib.sha256(data).hexdigest())
        info = dict(version="1.2.3", files={"sample": meta})
        values = []
        def record(*args):
            values.append(args)
        with patch.object(u, "urlopen", return_value=io.BytesIO(data)), \
                patch.object(u.time, "monotonic", side_effect=[i / 8 for i in range(9)]):
            u.download(info, "sample", io.BytesIO(), record)
        self.assertEqual([v[0] for v in values], [0, 50, 99, 100])
        self.assertEqual(values[1], (50, len(data) // 2, len(data), 512 * 1024))
        self.assertEqual(u.format_size(2.5 * 1024**2), "2.5 MB")
        values.clear()
        meta["sha256"] = "bad"
        with patch.object(u, "urlopen", side_effect=lambda *a, **kw: io.BytesIO(data)):
            with self.assertRaises(ValueError):
                u.download(info, "sample", io.BytesIO(), record)
        self.assertNotIn(100, [v[0] for v in values])
        self.assertEqual(values.count((0, 0, len(data), 0.0)), len(u.PACKAGE_PROXIES) + 2)

    def test_installed_update_rolls_back_every_component(self):
        for failure in ("self_test", "timeout", "window_exit", "no_ack", "missing_old_icon"):
            with self.subTest(failure=failure):
                root = self.root / failure
                temp = root / ".picker-test"
                (temp / "_internal").mkdir(parents=True)
                (root / "_internal").mkdir()
                name = "随机点名.exe"
                helper = temp / "随机点名_onedir.exe"
                helper.write_bytes(b"new")
                for item in ("Uninstall.exe", "picker.ico", "test.dll"):
                    (temp / "_internal" / item).write_bytes(b"new")
                for item in (name, "Uninstall.exe", "_internal/test.dll", "picker.ico",
                             "names.txt", "config.json", "progress.json"):
                    if item != "picker.ico" or failure != "missing_old_icon":
                        (root / item).write_bytes(b"old")
                expected = {p: p.read_bytes() for p in root.rglob("*")
                            if temp not in p.parents and p.is_file()}
                test, window = Mock(), Mock()
                test.wait.return_value = int(failure == "self_test")
                if failure == "timeout":
                    test.wait.side_effect = [subprocess.TimeoutExpired("test", 60), 0]
                window.poll.return_value = None if failure == "no_ack" else 1
                launch = Mock(side_effect=[test, window, Mock()])
                with patch.multiple(u, ROOT=temp, EXE=helper, launch=launch), \
                        patch.object(u.time, "monotonic", side_effect=[0, 61] if failure == "no_ack" else [0, 1]):
                    self.assertEqual(u.install(name), 1)
                launch.assert_called_with(root / name, "--rollback")
                self.assertEqual({p: p.read_bytes() for p in root.rglob("*")
                                  if temp not in p.parents and p.is_file()}, expected)
                self.assertFalse((temp / ".complete").exists())

    def test_real_restart_failure_restores_old_files(self):
        temp = self.root / ".picker-test"
        temp.mkdir()
        for folder, contents in [(self.root, "old"), (temp, "new")]:
            (folder / "_internal").mkdir()
            (folder / "_internal/test.dll").write_text(contents)
            (folder / "picker.exe").write_text(contents)
        child = Mock()
        child.wait.return_value = 0
        child.poll.return_value = 1
        with patch.multiple(u, ROOT=temp, EXE=temp / "picker.exe",
                            launch=Mock(return_value=child)):
            self.assertEqual(u.install("picker.exe"), 1)
            u.launch.assert_called_with(self.root / "picker.exe", "--rollback")
        self.assertEqual((self.root / "picker.exe").read_text(), "old")
        self.assertEqual((self.root / "_internal/test.dll").read_text(), "old")
