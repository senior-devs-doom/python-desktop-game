# -*- mode: python ; coding: utf-8 -*-
# Build: pyinstaller main.spec   ->   dist/20 seconds 2 die/
import os

assets = [(os.path.join('assets', f), 'assets') for f in os.listdir('assets')
          if os.path.isfile(os.path.join('assets', f)) and not f.endswith('.mp3')]  # skip unused mp3 and oldassets/

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=assets + [('game/sprites.json', 'game')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='20 seconds 2 die',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=['player.ico'],
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='20 seconds 2 die')
