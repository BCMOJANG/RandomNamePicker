# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：默认生成单文件、无控制台的 Windows 程序。

在本目录下执行：
    python -m PyInstaller name_picker.spec --noconfirm
产物：
    dist/随机点名.exe

保留 PyInstaller 钩子收集的 Qt 运行库和插件，避免精简 DLL 导致其他设备无法启动。
"""
import os

HERE = os.path.dirname(os.path.abspath(SPEC))

# 设 NP_BUILD_CONSOLE=1 可构建带控制台的调试版（能看到 traceback），产物名带 _debug
CONSOLE = os.environ.get('NP_BUILD_CONSOLE') == '1'
# 设 NP_BUILD_ONEDIR=1 可构建成文件夹模式（不压缩、启动不用解包，启动更快）
ONEDIR = os.environ.get('NP_BUILD_ONEDIR') == '1'
BASE_NAME = '随机点名' + ('_debug' if CONSOLE else '') + ('_onedir' if ONEDIR else '')

a = Analysis(
    [os.path.join(HERE, 'name_picker.py')],
    pathex=[HERE],
    binaries=[],
    datas=[(os.path.join(HERE, 'picker.ico'), '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=2,
)

pyz = PYZ(a.pure)

if ONEDIR:
    # 文件夹模式：exe + 一堆依赖文件同目录，启动时不需要解包
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name=BASE_NAME,
        icon=os.path.join(HERE, 'picker.ico'),
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=CONSOLE,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        upx_exclude=[],
        name=BASE_NAME,
    )
else:
    # 单文件模式（默认）：所有东西打进一个 exe，运行时解包到临时目录
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name=BASE_NAME,
        icon=os.path.join(HERE, 'picker.ico'),
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,               # UPX 能再小一点，但容易被杀软误报，默认不开
        upx_exclude=[],
        runtime_tmpdir=None,
        console=CONSOLE,         # 无控制台窗口（NP_BUILD_CONSOLE=1 时为调试版）
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )
