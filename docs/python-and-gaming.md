# Python packages and gaming

The AMD64 live image does not enable piwheels. The optional installer lives at
`python -m desktop.capabilities` when run from the prototype directory (or
`/opt/ace-os` in the live image). It requires an active virtual environment.
Use `--piwheels PACKAGE` only on supported 32-bit Raspberry Pi OS with the
matching system Python. The check covers Bookworm/Python 3.11 and Trixie/Python
3.13. The piwheels path accepts binary packages only. The normal path uses pip
without adding piwheels. Verify the Pi path on hardware before putting it in a
Pi image. See https://www.piwheels.org/faq.html.

Steam and Proton are an optional AMD64 desktop feature. The launcher shows
Steam when the client exists. The Capabilities window reports whether Steam and
a DRM render node are visible. A render node alone does not prove hardware
Vulkan, compatible 32-bit drivers, or game performance. On a real candidate,
check Vulkan and the graphics drivers first, then run Steam and a representative
Proton game with a persistent game library. See
https://github.com/ValveSoftware/Proton/wiki/Requirements.
