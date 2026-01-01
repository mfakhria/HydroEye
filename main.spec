# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main.py'],
    pathex=['.venv/Lib/site-packages'],  # Sesuaikan path ini jika menggunakan virtual environment
    binaries=[],
    datas=[('ultralytics_yolov5_master', 'ultralytics_yolov5_master'), 
           ('img', 'img'), 
           ('credentials', 'credentials')],
    hiddenimports=['gspread', 'torch', 'oauth2client'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=True,  # Ubah ke True untuk debugging masalah file
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='main',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # Nonaktifkan UPX untuk menghindari masalah kompresi
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
