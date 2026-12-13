# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['turk_iptv_desktop.py'],
    pathex=[],
    binaries=[],
    datas=[('index.html', '.'), ('icon.jpg', '.'), ('default_playlist.m3u', '.'), ('version.json', '.'), ('legacy_map.json', '.'), ('vendor', 'vendor'), ('assets', 'assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='TurkIPTV_Desktop',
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
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='TurkIPTV_Desktop',
)
