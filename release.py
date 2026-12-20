"""Build release metadata on CI. Private key is needed only by the signing step."""
import hashlib
import json
import os
from pathlib import Path
import sys
import zipfile

from build_info import VERSION

out = Path("release")


def prepare():
    key = os.environ["SIGNING_PUBLIC_KEY"]
    if len(bytes.fromhex(key)) != 32 or os.environ["GITHUB_REF_NAME"] != "v" + VERSION:
        raise ValueError("Check release tag and public key")
    date = os.environ["RELEASE_DATE"]
    Path("build_info.py").write_text(
        f'VERSION = {VERSION!r}\nRELEASE_DATE = {date!r}\nPUBLIC_KEY = {key!r}\n',
        encoding="utf-8")


def package(arch):
    out.mkdir(exist_ok=True)
    stem = "RandomNamePicker-" + arch
    root = Path("dist/随机点名_onedir")
    with zipfile.ZipFile(out / (stem + "-folder.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for path in root.rglob("*"):
            if path.is_file():
                z.write(path, path.relative_to(root))


def sign():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(os.environ["SIGNING_KEY"]))
    if key.public_key().public_bytes_raw().hex() != os.environ["SIGNING_PUBLIC_KEY"].lower():
        raise ValueError("Signing key mismatch")
    files = {}
    for arch in ("x64", "x86"):
        for suffix in ("-folder.zip", "-setup.exe"):
            path = out / ("RandomNamePicker-" + arch + suffix)
            files[path.name] = dict(size=path.stat().st_size,
                                    sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    sums = "".join(f"{meta['sha256']}  {name}\n" for name, meta in files.items())
    (out / "SHA256SUMS.txt").write_text(sums, encoding="ascii")
    data = json.dumps(dict(version=VERSION, release_date=os.environ["RELEASE_DATE"],
                           files=files), indent=2).encode()
    (out / "update.json").write_bytes(data)
    (out / "update.json.sig").write_bytes(key.sign(data))


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare()
    elif sys.argv[1] == "package":
        package(sys.argv[2])
    elif sys.argv[1] == "sign":
        sign()
