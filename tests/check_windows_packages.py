"""在 Windows 上验证两种打包产物的架构和独立启动能力。"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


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
        if source.is_dir():
            # Run a real helper, including the legacy caller used by v1.2.1.
            env["NP_RESTART_SMOKE"] = "1"
            for legacy in (True, False):
                staged = folder / (".picker-legacy" if legacy else ".picker-checktest")
                shutil.copytree(source, staged)
                helper_exe = staged / exe.name
                if not legacy:
                    exe = exe.rename(folder / "随机点名.exe")
                    (folder / "Uninstall.exe").write_bytes(b"old")
                    (folder / "picker.ico").write_bytes(b"old")
                names = (folder / "names.txt").read_bytes()
                args = [str(helper_exe), "--install-update", exe.name]
                if not legacy:
                    args.append("--handshake")
                with subprocess.Popen(args, cwd=staged, env=env) as helper:
                    if not legacy:
                        deadline = time.monotonic() + 60
                        while not (staged / ".ready").exists():
                            if helper.poll() is not None or time.monotonic() >= deadline:
                                helper.kill()
                                raise RuntimeError("Update helper not ready")
                            time.sleep(.1)
                        (staged / ".install").touch()
                    if helper.wait(timeout=150):
                        raise RuntimeError("Restart acknowledgement failed")
                time.sleep(3)
                if staged.exists():
                    raise RuntimeError("Completed update left a staging directory")
                if not exe.is_file() or (folder / "names.txt").read_bytes() != names:
                    raise RuntimeError("Update cleanup removed installed files")
                for name in ("Uninstall.exe", "picker.ico"):
                    if legacy:
                        if (folder / name).exists():
                            raise RuntimeError("Portable update created installer files")
                    elif (folder / name).read_bytes() != (source / "_internal" / name).read_bytes():
                        raise RuntimeError(f"Installed update did not replace {name}")
        print(f"{arch} {'folder' if source.is_dir() else 'single'} startup OK")


if __name__ == "__main__":
    for package in ("随机点名.exe", "随机点名_onedir"):
        check_package(Path("dist", package), sys.argv[1])
