import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import release


class ReleaseTests(unittest.TestCase):
    def test_installer_names_across_two_releases(self):
        key = Ed25519PrivateKey.generate()
        self.enterContext(patch.dict(os.environ, SIGNING_KEY=key.private_bytes_raw().hex(),
                                     RELEASE_DATE="2026-01-01"))
        self.enterContext(patch.object(release, "PUBLIC_KEY", key.public_key().public_bytes_raw().hex()))
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        docs = root / "docs"
        docs.mkdir()
        for name in ("README.md", "docs/index.html", "docs/update.json"):
            shutil.copyfile(name, root / name)
        for version in ("9.8.1", "9.8.2"):
            out = root / version
            out.mkdir()
            for arch in ("x64", "x86"):
                (out / f"RandomNamePicker-{arch}-setup.exe").write_bytes(b"installer")
                (out / f"RandomNamePicker-{arch}-folder.zip").write_bytes(b"package")
            with patch.multiple(release, VERSION=version, out=out):
                release.sign()
                release.publish(docs)
            files = json.loads((docs / "update.json").read_bytes())["files"]
            for arch in ("x64", "x86"):
                stem = f"RandomNamePicker-{arch}"
                self.assertFalse((out / f"{stem}-setup.exe").exists())
                for name in (f"{stem}-setup-v{version}.exe", f"{stem}-folder.zip"):
                    self.assertIn(name, files)
                    self.assertIn(name, (out / "SHA256SUMS.txt").read_text())
                    self.assertTrue((docs / "downloads" / f"v{version}" / name).is_file())
