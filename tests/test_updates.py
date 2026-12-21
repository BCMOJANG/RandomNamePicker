import hashlib
import io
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
        path = self.root / "sample"
        info = dict(version="1.2.3", files={"sample": dict(
            size=3, sha256=hashlib.sha256(b"abc").hexdigest())})
        with patch.object(u, "urlopen", side_effect=[io.BytesIO(b"bad"), io.BytesIO(b"abc")]):
            u.download(info, "sample", path)
            self.assertEqual(path.read_bytes(), b"abc")
        with patch.object(u, "urlopen", side_effect=[io.BytesIO(b"bad"), io.BytesIO(b"bad")]):
            with self.assertRaises(ValueError):
                u.download(info, "sample", path)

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
        data = b"x" * (512 * 1024)
        meta = dict(size=len(data), sha256=hashlib.sha256(data).hexdigest())
        info = dict(version="1.2.3", files={"sample": meta})
        values = []
        def record(*args):
            values.append(args)
        with patch.object(u, "urlopen", return_value=io.BytesIO(data)), \
                patch.object(u.time, "monotonic", side_effect=[i / 8 for i in range(9)]):
            u.download(info, "sample", self.root / "sample", record)
        self.assertEqual([v[0] for v in values], [0, 50, 99, 100])
        self.assertEqual(values[1], (50, len(data) // 2, len(data), 512 * 1024))
        self.assertEqual(u.format_size(2.5 * 1024**2), "2.5 MB")
        values.clear()
        meta["sha256"] = "bad"
        with patch.object(u, "urlopen", side_effect=[io.BytesIO(data), io.BytesIO(data)]):
            with self.assertRaises(ValueError):
                u.download(info, "sample", self.root / "sample", record)
        self.assertNotIn(100, [v[0] for v in values])
        self.assertEqual(values.count((0, 0, len(data), 0.0)), 2)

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
