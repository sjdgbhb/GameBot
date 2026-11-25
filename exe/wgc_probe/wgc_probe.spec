# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置 — WGC Windows 10 崩溃诊断探针。

独立诊断工具，不属于正式任务包；使用主环境 64 位 Python 3.12 打包：
    uv run python -m PyInstaller exe/wgc_probe/wgc_probe.spec --noconfirm
"""

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

block_cipher = None
project_root = Path(os.getcwd()).resolve()

exe_name = "wgc_probe"

datas = []
binaries = []
hiddenimports = ["numpy", "ctypes.wintypes"]

wc = collect_all("windows_capture")
datas += wc[0]
binaries += wc[1]
hiddenimports += wc[2]

for pkg in ("cv2", "shapely", "pyclipper"):
    pkg_datas, pkg_binaries, pkg_hiddenimports = collect_all(pkg)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hiddenimports

datas += collect_data_files("rapidocr")
hiddenimports += ["rapidocr", "onnxruntime"]
hiddenimports += collect_submodules("rapidocr")
hiddenimports = [
    name for name in hiddenimports if name != "pytest" and not name.startswith(("pytest.", "shapely.tests"))
]

excludes = [
    "torch",
    "torchvision",
    "tensorrt",
    "pytest",
    "shapely.tests",
    "openvino",
    "paddle",
    "paddleocr",
    "pandas",
    "matplotlib",
    "scipy",
    "fastapi",
    "uvicorn",
    "pydantic",
    "tkinter",
    "GameBot.web",
    "GameBot.inference",
    "GameBot.runner.tasks",
    "GameBot.runner.business",
    "GameBot.runner.ui",
    "GameBot.dm_bridge",
]

a = Analysis(
    [str(project_root / "exe" / "wgc_probe" / "wgc_probe.py")],
    pathex=[str(project_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=exe_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name=exe_name,
)
