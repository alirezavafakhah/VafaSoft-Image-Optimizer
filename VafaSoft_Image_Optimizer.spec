# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

block_cipher = None
root_dir = Path(SPECPATH)
app_dir = root_dir / "VafaSoft_Image_Optimizer"

a = Analysis(
    [str(app_dir / "main.py")],
    pathex=[str(app_dir)],
    binaries=[],
    datas=[
        (str(app_dir / "assets"), "VafaSoft_Image_Optimizer/assets"),
        (str(app_dir / "config"), "VafaSoft_Image_Optimizer/config"),
        (str(app_dir / "lang"), "VafaSoft_Image_Optimizer/lang"),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="VafaSoft_Image_Optimizer_Pro",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(app_dir / "assets" / "app_icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="VafaSoft_Image_Optimizer_Pro",
)

