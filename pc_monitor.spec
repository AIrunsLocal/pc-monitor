# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for PC Performance Monitor — single .exe build."""

import os

ROOT = os.path.abspath('.')

a = Analysis(
    ['app.py'],
    pathex=[ROOT],
    datas=[
        ('templates', 'templates'),
        ('static', 'static'),
        ('discover.ps1', '.'),
        ('collect.ps1', '.'),
    ],
    hiddenimports=[
        'win32pdh',
        'win32api',
        'win32com',
        'pywintypes',
        'pythoncom',
        'clr',
        'webview',
        'webview.platforms.edgechromium',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PCMonitor',
    debug=False,
    strip=False,
    upx=True,
    console=False,          # no console window
    icon=None,              # add .ico path here if desired
    uac_admin=False,
)
