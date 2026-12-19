"""在 Windows 上验证两种打包产物的架构和独立启动能力。"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def check_package(source, arch):
    with tempfile.TemporaryDirectory(prefix="点名 测试 ") as tmp:
        folder = Path(tmp, "程序")
        if source.is_dir():
            shutil.copytree(source, folder)
            exe = folder / (source.name + ".exe")
        else:
            folder.mkdir()
            exe = folder / source.name
            shutil.copy2(source, exe)

        with exe.open("rb") as binary:
            binary.seek(0x3c)
            binary.seek(int.from_bytes(binary.read(4), "little"))
            machine = {"x86": b"\x4c\x01", "x64": b"\x64\x86"}[arch]
            if binary.read(6) != b"PE\0\0" + machine:
                raise RuntimeError(f"{exe.name} 不是 {arch} Windows 程序")

        # 切到与程序不同的工作目录，避免依赖开发环境中的 Python 或 Qt。
        env = os.environ.copy()
        for key in ("PYTHONHOME", "PYTHONPATH", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
            env.pop(key, None)
        root = os.environ["SystemRoot"]
        env.update(PATH=os.pathsep.join([os.path.join(root, "System32"), root]),
                   QT_QPA_PLATFORM="windows")
        subprocess.run([str(exe), "--smoke-test"], cwd=tmp, env=env, timeout=60, check=True)
        if not (folder / "names.txt").read_text(encoding="utf-8").strip():
            raise RuntimeError("程序未能在 EXE 目录创建默认名单")
        if (folder / "progress.json").exists():
            raise RuntimeError("启动自检意外消耗了点名名额")
        print(f"{arch} {'folder' if source.is_dir() else 'single'} startup OK")


if __name__ == "__main__":
    for package in ("随机点名.exe", "随机点名_onedir"):
        check_package(Path("dist", package), sys.argv[1])
