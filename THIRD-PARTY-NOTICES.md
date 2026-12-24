# Third-party notices

Ace OS source in this repository is licensed under the GNU General Public License, version 3 or later. See [LICENSE](LICENSE). The components below are written by other people and keep their own licences.

## Files kept in this repository

| File | Project | Licence |
| --- | --- | --- |
| `prototype/brand/bricolage.ttf` | Bricolage Grotesque | SIL Open Font License 1.1, [text](prototype/brand/OFL-Bricolage-Grotesque.txt) |
| `prototype/brand/press-start-2p.ttf` | Press Start 2P | SIL Open Font License 1.1, [text](prototype/brand/OFL-Press-Start-2P.txt) |

## Built into the Ace Boot Studio packages

PyInstaller collects these when the Windows, Linux and macOS packages are built. `scripts/requirements-boot-studio-media.txt` pins the direct dependencies for every platform. `scripts/constraints-boot-studio.txt` also pins the indirect ones, and only the Windows build uses it.

| Component | Licence | Source |
| --- | --- | --- |
| CPython and its standard library | PSF-2.0 | <https://www.python.org/> |
| Tcl/Tk, used by tkinter | Tcl/Tk licence (BSD style) | <https://www.tcl-lang.org/> |
| OpenSSL, zlib, bzip2, XZ, libffi, SQLite and expat, shipped inside CPython | Apache-2.0, Zlib, bzip2, 0BSD, MIT, public domain, MIT | <https://docs.python.org/3/license.html> |
| PyInstaller bootloader | GPL-2.0-or-later with the PyInstaller bootloader exception | <https://github.com/pyinstaller/pyinstaller> |
| PyInstaller run-time hooks | Apache-2.0 | <https://github.com/pyinstaller/pyinstaller-hooks-contrib> |
| pycdlib 1.22.0 | LGPL-2.1-only | <https://github.com/clalancette/pycdlib> |
| pyfatfs 1.1.0 | MIT | <https://github.com/nathanhi/pyfatfs> |
| fs (PyFilesystem2) 2.4.16 | MIT | <https://github.com/PyFilesystem/pyfilesystem2> |
| setuptools 80.9.0, including the libraries it vendors | MIT, with Apache-2.0 and BSD parts | <https://github.com/pypa/setuptools> |
| six 1.17.0 | MIT | <https://github.com/benjaminp/six> |
| appdirs 1.4.4 | MIT | <https://github.com/ActiveState/appdirs> |
| Microsoft Visual C++ and Universal C run-time (Windows package only) | Microsoft redistributable terms. A system library of the platform, not part of Ace OS. | <https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files> |

pycdlib is under the LGPL. Its source is available from the link above at the pinned version, and the Boot Studio source and build recipe in this repository let you rebuild the package with a changed copy.

Boot Studio can start Raspberry Pi Imager when it is already installed. Imager is not included in any Ace package.

## Boot images and installed systems

The image recipes in `scripts/` assemble Debian 13 systems from Debian's own archives at build time. Those images contain many packages under their own licences, each recorded in `/usr/share/doc/*/copyright` inside the image. They include packages from Debian's `non-free-firmware` area, and the full desktop can include Debian's `steam-installer`, which downloads Valve's proprietary Steam client. None of that is source in this repository, and none of it is part of the Ace Boot Studio packages.
