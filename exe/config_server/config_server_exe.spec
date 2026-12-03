# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置 — GameBot 配置服务器（随 Electron 分发的后端子进程）。

与任务 exe 的差异：配置器是编辑端，需要完整 config/data 树（全部任务/英雄/场景），
故整目录打进 _internal/GameBot/config/data——Config 默认解析路径
（Path(__file__).parent.parent / "data"）在 frozen 布局下零改动生效。
用户数据（SQLite）在 %LOCALAPPDATA%/GameBot/，不进包。

在主环境（.venv，64 位 Python 3.12）中运行：
    uv run python -m PyInstaller exe/config_server/config_server_exe.spec --noconfirm
"""

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

block_cipher = None
project_root = Path(os.getcwd()).resolve()

# 完整出厂配置树：任务/英雄/场景/物品表全部 TOML
datas = [(str(project_root / 'src' / 'GameBot' / 'config' / 'data'), 'GameBot/config/data'),
         (str(project_root / 'src' / 'GameBot' / 'config_ui' / 'config_ui.toml'), 'GameBot/config_ui'),
         (str(project_root / 'src' / 'GameBot' / 'config_ui' / 'frontend' / 'dist'), 'GameBot/config_ui/frontend/dist')]
binaries = []

# uvicorn/fastapi 的懒加载子模块 PyInstaller 探测不全
hiddenimports = collect_submodules('uvicorn') + [
    'tomli',
    'tomlkit',
    'sqlite3',
]

a = Analysis(
    ['config_server_exe.py'],
    pathex=[str(project_root / 'src')],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # 配置服务端不用的重依赖，防止被误收进包
        'cv2', 'onnxruntime', 'rapidocr', 'windows_capture', 'dm_bridge',
        'torch', 'numpy', 'PIL', 'win32api', 'pywintypes',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='gamebot-config-server',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
