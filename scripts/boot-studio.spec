# -*- mode: python ; coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
import os
import re
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_entry_point, copy_metadata

source = Path(SPECPATH)
logo = source / 'boot-studio.png'
if not logo.exists():
    logo = source.parent / 'prototype' / 'brand' / 'boot-studio.png'
plugins, plugin_modules = collect_entry_point('fs.opener')

# The release workflow supplies the four-part version. Local builds are 0.0.0.0.
version = os.environ.get('ACE_BOOT_STUDIO_VERSION', '0.0.0.0')
if not re.fullmatch(r'\d+(\.\d+){3}', version) or any(int(part) > 65535 for part in version.split('.')):
    raise SystemExit('ACE_BOOT_STUDIO_VERSION must look like 0.4.0.0, with each part at most 65535')
version_info = None
if sys.platform == 'win32':
    # Signing services check that the product name and version are set in the file.
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct,
        VSVersionInfo)
    numbers = tuple(int(part) for part in version.split('.'))
    version_info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo([StringTable('080904B0', [
                StringStruct('CompanyName', 'Ace Media'),
                StringStruct('FileDescription', 'Ace Boot Studio'),
                StringStruct('FileVersion', version),
                StringStruct('InternalName', 'Ace Boot Studio'),
                StringStruct('LegalCopyright', 'Copyright (C) 2026 Ace Media. GPL-3.0-or-later.'),
                StringStruct('OriginalFilename', 'Ace-Boot-Studio-Windows-x64.exe'),
                StringStruct('ProductName', 'Ace Boot Studio'),
                StringStruct('ProductVersion', version),
            ])]),
            VarFileInfo([VarStruct('Translation', [0x0809, 1200])]),
        ])

analysis = Analysis(
    [str(source / 'boot_studio.py')], pathex=[str(source)],
    datas=[(str(logo), '.')] + plugins + copy_metadata('fs') + copy_metadata('pyfatfs'),
    hiddenimports=plugin_modules + ['boot_studio_platform', 'boot_studio_writer'],
)
# Only the macOS signing job sets an identity. Without one the build is unchanged.
codesign_identity = os.environ.get('ACE_MAC_CODESIGN_IDENTITY') or None
entitlements = str(source / 'boot-studio-entitlements.plist') if codesign_identity else None
exe = EXE(PYZ(analysis.pure), analysis.scripts, analysis.binaries, analysis.datas,
          name='Ace Boot Studio', console=False, upx=False, version=version_info,
          codesign_identity=codesign_identity, entitlements_file=entitlements)
if sys.platform == 'darwin':
    app = BUNDLE(exe, name='Ace Boot Studio.app',
                 bundle_identifier='ninja.acemedia.os.bootstudio',
                 codesign_identity=codesign_identity, entitlements_file=entitlements,
                 # macOS bundle versions have three parts.
                 version=version.rsplit('.', 1)[0])
