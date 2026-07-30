# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

project_root = Path(SPEC).resolve().parent
runtime_root = project_root / "runtime" / "sigrok-cli"

datas = [
    (str(project_root / "assets" / "nanodla.svg"), "assets"),
]
if runtime_root.exists():
    for runtime_name in ("sigrok-cli.exe", "python34.dll", "COPYING"):
        datas.append(
            (str(runtime_root / runtime_name), "runtime/sigrok-cli")
        )
    datas.append(
        (
            str(
                runtime_root
                / "share"
                / "sigrok-firmware"
                / "fx2lafw-sigrok-fx2-8ch.fw"
            ),
            "runtime/sigrok-cli/share/sigrok-firmware",
        )
    )

analysis = Analysis(
    [str(project_root / "main.py")],
    pathex=[str(project_root / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(analysis.pure)

exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="nanoDLA Studio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    icon=str(project_root / "assets" / "nanodla.ico"),
    codesign_identity=None,
    entitlements_file=None,
)

collection = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="nanoDLA Studio",
)
