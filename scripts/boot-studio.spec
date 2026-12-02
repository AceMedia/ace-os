# -*- mode: python ; coding: utf-8 -*-
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_entry_point, copy_metadata

source = Path(SPECPATH)
logo = source / 'boot-studio.png'
if not logo.exists():
    logo = source.parent / 'prototype' / 'brand' / 'boot-studio.png'
plugins, plugin_modules = collect_entry_point('fs.opener')
analysis = Analysis(
    [str(source / 'boot_studio.py')], pathex=[str(source)],
    datas=[(str(logo), '.')] + plugins + copy_metadata('fs') + copy_metadata('pyfatfs'),
    hiddenimports=plugin_modules + ['boot_studio_platform', 'boot_studio_writer'],
)
exe = EXE(PYZ(analysis.pure), analysis.scripts, analysis.binaries, analysis.datas,
          name='Ace Boot Studio', console=False, upx=False)
if sys.platform == 'darwin':
    app = BUNDLE(exe, name='Ace Boot Studio.app',
                 bundle_identifier='ninja.acemedia.os.bootstudio')
