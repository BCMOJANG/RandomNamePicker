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
                                launch=Mock(return_value=child)):
                self.assertEqual(u.install("点名.exe"), int(failed))
            expected = "old" if failed else "new"
            self.assertEqual((self.root / "点名.exe").read_text(), expected)
            self.assertEqual((self.root / "_internal/test.dll").read_text(), expected)
            self.assertEqual((self.root / "names.txt").read_text(), "keep")
