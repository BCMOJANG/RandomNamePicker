"""Build release metadata on CI. Private key is needed only by the signing step."""
import hashlib
import json
import os
from pathlib import Path
import sys
import shutil
import zipfile

from build_info import VERSION

out = Path("release")
PUBLIC_KEY = Path("release-public.hex").read_text().strip()


def prepare():
    key = PUBLIC_KEY
    if len(bytes.fromhex(key)) != 32 or os.environ["GITHUB_REF_NAME"] not in ("main", "v" + VERSION):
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
    if key.public_key().public_bytes_raw().hex() != PUBLIC_KEY.lower():
        raise ValueError("Signing key mismatch")
    files = {}
    for arch in ("x64", "x86"):
        stem = "RandomNamePicker-" + arch
        installer = out / f"{stem}-setup-v{VERSION}.exe"
        original = out / f"{stem}-setup.exe"
        if original.exists():
            original.replace(installer)
        # Already installed clients request the ZIP by its fixed name.
        for path in (out / (stem + "-folder.zip"), installer):
            files[path.name] = dict(size=path.stat().st_size,
                                    sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    sums = "".join(f"{meta['sha256']}  {name}\n" for name, meta in files.items())
    (out / "SHA256SUMS.txt").write_text(sums, encoding="ascii")
    data = json.dumps(dict(version=VERSION, release_date=os.environ["RELEASE_DATE"],
                           files=files), indent=2).encode()
    (out / "update.json").write_bytes(data)
    (out / "update.json.sig").write_bytes(key.sign(data))


def download_links(text, previous, tag):
    text = text.replace("v" + previous, tag)
    for arch in ("x64", "x86"):
        stem = "RandomNamePicker-" + arch + "-setup"
        text = text.replace(stem + ".exe", f"{stem}-{tag}.exe")
    return text


def publish(docs):
    tag = "v" + VERSION
    root = docs / "downloads"
    manifest = (out / "update.json").read_bytes()
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    signature = (out / "update.json.sig").read_bytes()
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(PUBLIC_KEY)).verify(signature, manifest)
    info = json.loads(manifest)
    # Switch download links only when the verified packages are published.
    page = docs / "index.html"
    previous = json.loads((docs / "update.json").read_bytes())["version"]
    html = download_links(page.read_text(encoding="utf-8"), previous, tag)
    readme = docs.parent / "README.md"
    before, heading, rest = readme.read_text(encoding="utf-8").partition("## 下载 ")
    links, boundary, after = rest.partition("\n## ")
    links = download_links(links, previous, tag)
    if info["version"] != VERSION or tag not in html:
        raise ValueError("Site and release version mismatch")
    for name, meta in info["files"].items():
        if f"/downloads/{tag}/{name}" not in html or f"/downloads/{tag}/{name}" not in links:
            raise ValueError(f"Missing download link: {name}")
        if hashlib.sha256((out / name).read_bytes()).hexdigest() != meta["sha256"]:
            raise ValueError(name)
    shutil.copytree(out, root / tag, dirs_exist_ok=True)
    page.write_text(html, encoding="utf-8")
    readme.write_text(before + heading + links + boundary + after, encoding="utf-8")
    for name in ("update.json", "update.json.sig"):
        shutil.copy2(out / name, docs / name)
    for old in root.glob("v*"):
        if old.is_dir() and old.name != tag and old.name[1:].replace(".", "").isdigit():
            shutil.rmtree(old)


if __name__ == "__main__":
    if sys.argv[1] == "publish":
        publish(Path(sys.argv[2]))
        sys.exit(0)
    if sys.argv[1] == "prepare":
        prepare()
    elif sys.argv[1] == "package":
        package(sys.argv[2])
    elif sys.argv[1] == "sign":
        sign()
