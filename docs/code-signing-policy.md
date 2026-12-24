# Code signing policy

> Draft. No Ace OS download is signed yet. This page describes how signing will work once a signing service has accepted the project. Until then, check a download against its published SHA-256 file.

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

## What is signed

Only **Ace Boot Studio for Windows** (`Ace-Boot-Studio-Windows-x64.exe`) is signed with this certificate. The boot images, ISO files and Linux packages are not Windows programs. They are covered by their SHA-256 files, and installed systems verify updates with the Ace archive key described in [Signed Ace desktop updates](signed-updates.md).

Every signed file is built by the [Ace Boot Studio desktop packages workflow](../.github/workflows/ace-boot-studio-package.yml) on GitHub-hosted runners, from a commit in [AceMedia/ace-os](https://github.com/AceMedia/ace-os). Nothing built on a personal machine is signed. Each signing request is approved by hand before the certificate is used.

## Team roles

| Role | Who |
| --- | --- |
| Committers and reviewers | [Shane Rounce (@AceMedia)](https://github.com/AceMedia) |
| Approvers | [Shane Rounce (@AceMedia)](https://github.com/AceMedia) |

Changes from anyone else arrive as pull requests and are reviewed by a committer before they are merged. Everyone with a role uses multi-factor authentication for GitHub and for the signing service.

## Privacy policy

This program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it.

Ace Boot Studio reads the release files you select and writes a new image file beside them. It opens a web page only when you choose a link, and it starts Raspberry Pi Imager only when you choose to write a drive. Raspberry Pi Imager is a separate program with its own policy. Boot Studio asks Imager to keep its telemetry off when it starts it.

## Changes to your computer and removal

Boot Studio is a single program file. It needs no installer, adds no services and changes no system settings. To remove it, delete the file. Writing to a USB drive erases that drive, so the writer asks you to choose the drive and confirm before anything is written.

## Reporting a problem

If a signed file looks wrong, or a file claims to be Ace Boot Studio and its signature or checksum does not match, [open an issue](https://github.com/AceMedia/ace-os/issues) and include the file's SHA-256.
