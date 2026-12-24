# Release and sign Ace Boot Studio

The [desktop packages workflow](../.github/workflows/ace-boot-studio-package.yml) builds Boot Studio for Linux x64, macOS arm64, macOS x86_64 and Windows x64 on GitHub-hosted runners. Start it by hand from the commit to release. It never publishes anything. It leaves artifacts on the run for a maintainer to check and attach to a release.

## Inputs

| Input | Use |
| --- | --- |
| `version` | Four numbers such as `0.4.0.0`, each at most 65535. Windows file properties get all four. The macOS bundle gets the first three. Use a new value for every release. |
| `mac_signing` | `none` builds unsigned macOS packages only. `developer-id` also runs the macOS signing job. Leave it as `none` until an Apple Developer ID is set up. |
| `signing` | `none` builds an unsigned Windows package. `signpath` or `azure` also runs the signing job. Leave it as `none` until one of those services is set up. |

## Windows build

The Windows job pins Python 3.13.17, PyInstaller and every Python package it installs (`scripts/requirements-boot-studio-media.txt` and `scripts/constraints-boot-studio.txt`). It sets `PYTHONHASHSEED` and takes `SOURCE_DATE_EPOCH` from the commit, so two builds of the same commit with the same Python give the same file. Two hosted-runner builds of commit 6f862c1 at version 0.5.0.0 produced the same SHA-256 (runs 51491387645 and 51502410097). A new runner image can still change the file. To move to a newer Python, change `python-version` in the Windows job and compare two runs again.

The job then starts the built program, checks that it stays open, and checks the product name and version in the file.

## Signing placeholder

The `windows-sign` job holds the steps for both services. Nothing in it runs while `signing` is `none`. It uses a GitHub environment named `release-signing`. Add yourself as a required reviewer on that environment before the first signed run, so each signing run waits for approval.

For SignPath, set:

| Kind | Name |
| --- | --- |
| Environment secret | `SIGNPATH_API_TOKEN` |
| Variable | `SIGNPATH_ORGANIZATION_ID` |
| Variable | `SIGNPATH_PROJECT_SLUG` |
| Variable | `SIGNPATH_SIGNING_POLICY_SLUG` |

The SignPath artifact configuration should expect a ZIP file containing one Windows executable named `Ace-Boot-Studio-Windows-x64.exe`, with the product name fixed to `Ace Boot Studio`.

For Azure Artifact Signing, create an app registration with a federated credential for this repository's `release-signing` environment, give it the certificate profile signer role, and set:

| Kind | Name |
| --- | --- |
| Variable | `AZURE_CLIENT_ID` |
| Variable | `AZURE_TENANT_ID` |
| Variable | `AZURE_SUBSCRIPTION_ID` |
| Variable | `AZURE_SIGNING_ENDPOINT` |
| Variable | `AZURE_SIGNING_ACCOUNT` |
| Variable | `AZURE_SIGNING_PROFILE` |

Neither set of steps has run against a real account.

## Checksums

A `.sha256` file must describe the file people download. Signing changes the file, so the checksum is written after signing, in the signing job. Never reuse the checksum of the unsigned build for a signed release. The same applies on macOS: staple the notarisation ticket first, then create the zip, then write its checksum.

## macOS notarisation

The macOS packages are unsigned. Gatekeeper warns about them. To remove the warning the build needs:

1. Membership of the Apple Developer Program and a **Developer ID Application** certificate, stored as a base64 `.p12` secret with its password.
2. `codesign` with the hardened runtime and a secure timestamp on the app bundle. PyInstaller can do this through `codesign_identity` and `entitlements_file` in the spec. A PyInstaller app normally needs the `com.apple.security.cs.allow-unsigned-executable-memory` entitlement.
3. `xcrun notarytool submit --wait` with an App Store Connect API key, then `xcrun stapler staple` on the `.app`.
4. `ditto` to make the zip from the stapled app, then the checksum.

The `mac-sign` job holds these steps. Nothing in it runs while `mac_signing` is `none`, and the unsigned `mac-package` job is unchanged. The job builds the app again with the certificate, so the libraries inside the single-file program are signed too, then notarises, staples, zips and writes the checksum. It saves `ace-boot-studio-macos-<arch>-signed`.

It uses the `release-signing` environment. Set:

| Kind | Name |
| --- | --- |
| Environment secret | `MACOS_CERTIFICATE_P12` (base64 of the Developer ID Application `.p12`) |
| Environment secret | `MACOS_CERTIFICATE_PASSWORD` |
| Environment secret | `MACOS_NOTARY_KEY_P8` (the App Store Connect API key file's text) |
| Variable | `MACOS_SIGNING_IDENTITY`, for example `Developer ID Application: Your Name (TEAMID1234)` |
| Variable | `MACOS_NOTARY_KEY_ID` |
| Variable | `MACOS_NOTARY_ISSUER_ID` |

This job has never run. It needs an Apple Developer Program membership, so expect to fix details on its first run. The entitlement in `scripts/boot-studio-entitlements.plist` is the usual one for a PyInstaller app and may need changing.

## Before publishing

1. Download the artifacts from the run and compare `source-revision.txt` with the commit you meant to release.
2. For a signed build, open the Windows file's **Digital Signatures** tab and confirm the signer. An unsigned build has no such tab.
3. Attach the package and its `.sha256` file to the release together.
