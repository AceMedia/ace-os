# Signed Ace desktop updates

I publish the desktop as the `ace-os-desktop` Debian package. Images with the channel enabled check it shortly after desktop startup and during the existing hourly check. A new signed version appears in Notifications. I open **Ace Updates**, check the offered version and choose **Install Ace update**. For a desktop-only update, I choose **Apply now** when offered to reload the desktop session. The desktop can briefly go blank and return. If a system update needs a reboot, Ace Updates offers **Restart now** or **Later**. The package owns the Python desktop modules under `/opt/ace-os/desktop`. User settings and game data live separately.

I keep the Ace archive separate from my Debian sources and GitHub development notices. APT verifies the `InRelease` signature against the image's provisioned Ace public key, then checks the index and package hashes. The release metadata expires after seven days. Installation refreshes the metadata again and only accepts the same newer version that I confirmed.

## Build and publish

On the signing machine I use `dpkg-deb`, `dpkg-scanpackages`, `apt-ftparchive` and GnuPG. I keep the OpenPGP private key and its backup off the web server, and provide an existing signing fingerprint via `ACE_SIGNING_FINGERPRINT`.

```bash
bash scripts/package-ace-desktop.sh 0.1.0 /tmp/ace-desktop-baseline.deb
bash scripts/package-ace-desktop.sh 0.1.1 /tmp/ace-desktop-update.deb
bash scripts/publish-ace-channel.sh /tmp/ace-channel-new "$ACE_SIGNING_FINGERPRINT" /tmp/ace-desktop-update.deb
```

I publish the generated directory to my HTTPS host and keep the same public key in the next images. I regenerate and re-sign metadata before it expires, even when I have no new package. The current archive layout is the amd64 preview suite. I provision the channel at image build time.

```bash
sudo env ACE_CHANNEL_URL=https://updates.example.org/ace \
    ACE_CHANNEL_KEYRING=/tmp/ace-channel-new/ace-preview-keyring.gpg \
    ACE_CHANNEL_BASELINE=/tmp/ace-desktop-baseline.deb \
    bash scripts/build-desktop-live.sh /path/to/base.iso /path/to/output.iso
```

For the QEMU test I use a preview-only key, a persistent guest disc and the host-loopback feed at `http://10.0.2.2:8097`. The test configuration is local to the VM image. I use HTTPS and an owner-managed signing key before distributing a channel to other machines.

## VM result

I booted the persistent VM on 0.1.0, saw the 0.1.1 notice appear automatically, and installed it through Ace Updates. The package service read 0.1.1 back from dpkg after installation. I also fed APT a modified copy of the signed metadata and confirmed it rejected the bad signature.

For a new release I check the upgrade from the published desktop package in a disposable VM. The [candidate workflow](https://github.com/AceMedia/ace-os/actions/workflows/ace-surface-release-candidate.yml) installs the baseline and uses an isolated archive with a temporary QA key. It checks that Ace Updates rejects damaged signed metadata before it attempts the valid upgrade. It confirms the installed version after reboot and saves the candidate package and checksums with the guest evidence. The [0.1.16 release-version run](https://github.com/AceMedia/ace-os/actions/runs/47263210130) passed a clean install, graphical sign-in, the upgrade from 0.1.15 and version readback after reboot. I then signed the exact VM-tested 0.1.16 package on the Pi and published it. A separate check verified the HTTPS signature and package bytes and confirmed APT offers 0.1.16. The [combined 0.1.17 run](https://github.com/AceMedia/ace-os/actions/runs/47272613604) used that hosted package as its baseline and passed the install, sign-in, Media and post-reboot checks. I then published the exact 0.1.17 and Media 0.1.0 packages and verified both through the signed HTTPS archive.

## Hosted preview

The amd64 preview archive is served from `https://acemedia.ninja/ace-os-updates`. I sign on the Pi and publish the finished archive to a versioned directory on the AceMedia origin. The public path switches to the new directory atomically. The web host only needs the signed files and public key. The release signing subkey is passphrase-protected on the Pi and belongs to the archive primary key `44FB C4A8 3014 ECB1 98DD EFB2 16CB 6E3E 2E6E 7BB0`.

I trust the hosted key through image provisioning. The older VM-only key cannot authenticate this archive. I verified the hosted signature and package bytes over TLS and checked the offered 0.1.2 version with APT. To publish again, I build and sign in a new staging directory and switch the origin only after the files are in place. I renew the signed metadata before its seven-day validity runs out.

I rebooted the VM to confirm 0.1.1 was still installed, provisioned the hosted public key in the preview image, then installed 0.1.2 from Notifications and Ace Updates. After another reboot, Ace Updates reported 0.1.2 current. I opened Ace Files from the Skully Start button and checked the theme transition in both directions with Files open.

For the [0.1.18 release run](https://github.com/AceMedia/ace-os/actions/runs/47277489965), I verified a clean install, graphical sign-in, rejection of an invalid signature, the upgrade from 0.1.17 and the installed version after reboot. I published the exact tested package with the production key, then verified the public HTTPS signature and confirmed that APT offered 0.1.18.

For [0.1.21](https://github.com/AceMedia/ace-os/actions/runs/47287911520), I tested a fresh install and graphical sign-in, rejected damaged signed metadata, upgraded from 0.1.20 and confirmed the new version after reboot. I also switched to a second account and back to the first one. I signed and published the exact tested package through the Pi, then verified the public HTTPS signature, package bytes and the version offered by APT. This check used a disposable VM.

For [0.1.22](https://github.com/AceMedia/ace-os/actions/runs/47292872710), I tested a fresh install, graphical sign-in after removing the virtual ISO, the signed upgrade from 0.1.21 and version readback after reboot. I also switched accounts and checked Recovery with an unchanged NTFS source. I signed and published the exact package through the Pi and confirmed APT offered 0.1.22 over HTTPS. The offline installer and checksum are attached to the same VM run. The [preview tour](preview-tour.md) shows the verified VM screens.

For [0.1.23](https://github.com/AceMedia/ace-os/actions/runs/47305882180), I verified the clean install, sign-in, damaged metadata rejection, signed upgrade from 0.1.22 and readback after reboot. I switched to a second account and back. After signing the exact tested package through the Pi, I matched the public package and by-hash index to the verified files and confirmed that an isolated APT client offered 0.1.23 over HTTPS.

For [0.1.24](https://github.com/AceMedia/ace-os/actions/runs/47319298549), I verified the clean install, graphical sign-in, signed upgrade from 0.1.23, post-reboot version and second-account round trip. I also tested the Ace Store catalogue refresh, Mousepad install, open and removal, and read-only Recovery with a disposable NTFS source. I signed the exact VM-tested desktop package through the Pi, verified the public HTTPS bytes and confirmed APT offered 0.1.24. The exact offline installer and checksum are retained with the same VM run.

For [0.1.25](https://github.com/AceMedia/ace-os/actions/runs/47433030725), I tested a clean install, graphical sign-in, the signed upgrade from 0.1.24, version readback after reboot, account switching, and a Recovery backup from read-only NTFS. Ace Store installed, opened and removed Mousepad, keeping its source and download size visible after removal. I also tested a signed IGA Preview 30 upgrade and a first-time install, then opened a page from the packaged desktop entry and confirmed HTTP 200. I signed both exact packages on the Pi and verified their public HTTPS bytes and APT candidates. Surface hardware testing is separate.

For [0.1.26](https://github.com/AceMedia/ace-os/actions/runs/47559452549), I tested the Steam setup check and the signed desktop upgrade from 0.1.25 in the VM. I signed the exact package on the Pi, verified the public HTTPS package bytes and confirmed APT offers 0.1.26. Steam setup now shows available space on the setup drive and handles unavailable logs. Shredder’s Revenge and Valve Proton still need a physical Surface play test.

For [0.1.27](https://github.com/AceMedia/ace-os/actions/runs/47592242502), I tested the signed upgrade from 0.1.26 in the VM and checked the exact package through the public HTTPS archive after signing it on the Pi. Steam Menu Recovery is now available in Start when Steam is installed. I still need the physical Surface result for the missing menus and Shredder’s Revenge launch.

For [0.1.28](https://github.com/AceMedia/ace-os/actions/runs/47670530172), I tested the signed upgrade from 0.1.27 in the VM. I used a fixture to check Ace Feedback's Steam log discovery, redaction, report review, clipboard and prefilled GitHub draft. The test intercepted the browser handoff before posting. I signed the exact package on the Pi and verified the public HTTPS package and APT candidate.

On the origin I create the replacement symlink beside the current one and give it the same owner and group as the release directory before switching it into place. I check ownership on the link itself with `ls -ld` and use `chown -h` if needed. A root-owned link to an AceMedia-owned release returned HTTP 404 on this host. I retain the previous target for rollback, then compare the public signed metadata and package bytes with staging and check the candidate using an isolated APT cache. If any public check fails, I restore the previous link and verify HTTPS again.

I keep package versions immutable. The archive builder refuses to sign different bytes for a version already present in the previous channel, or to accept two different packages with the same name, version and architecture in one build. I use a new version when the package changes.

I verify the hosted bytes using the keyring provisioned before the release and the hash recorded by the VM run.

```sh
scripts/verify-ace-channel.sh "$ACE_CHANNEL_URL" "$ACE_TRUSTED_KEYRING" "$ACE_VERSION" "$ACE_TESTED_SHA256"
```

The verifier checks the HTTPS signature, the signed by-hash index, the indexed package digest and the downloaded package. I also check the proposed version with an isolated APT client.

The hosted archive advertises APT by-hash indexes. I publish the compressed and uncompressed package indexes under their signed SHA-256 and SHA-512 paths so a cached fixed-path index cannot be confused with the new release.


## Renew on the signing host

I keep a stable symlink to a versioned channel directory on the signing host.
A daily job can invoke the renewal script with the current signing fingerprint
and a separately provisioned public keyring. The job needs access to the
existing signing agent. It can run unattended only when the signing agent is
configured for that use.

```bash
ACE_CHANNEL_TRUST_KEYRING=/path/to/trusted-preview.gpg \
    bash scripts/renew-ace-channel.sh /path/to/staging/current "$ACE_SIGNING_FINGERPRINT"
```

The script leaves fresh metadata alone. At three days of validity or less, it
checks the current signature and signed package bytes, then creates a release
with a fresh expiry and switches the local symlink. I publish the signed
staging output to the HTTPS origin using the same versioned release process
as a package update.

## Updating an installed Surface preview

I connect the installed system to Wi-Fi from the taskbar and check its date with `timedatectl status`. A clock set years into the past or future can prevent both Steam and APT from verifying HTTPS certificates. If necessary I correct the date and time before downloading an update.

If the original Surface install says **Connection reset by peer** in Ace Updates, its local package service only recognises the preview account. I open **Ace Terminal** from my installed administrator account and paste this one line:

```bash
cd /opt/ace-os && sudo python3 -c 'from desktop.release_channel import check; print(check("0.1.9"))'
```

This invokes the updater shipped in the image directly, verifies its configured signed archive, and installs 0.1.9 with its dependencies. I enter my own administrator password. Once the result says `True` and shows `'installed': '0.1.9'`, I restart. I can then open **Notifications → Ace Updates → Check Ace channel** as my own user. If it returns `False`, the accompanying message explains why the update did not install. The Ace archive supplies the desktop package. Kernel and distribution security updates use Debian’s configured sources. A desktop update cannot recover a Wi-Fi password that was only held in memory before the original installation rebooted.

I installed the public 0.1.8 update from the original 0.1.1 Surface image in a disposable UEFI guest. APT verified my channel using the key shipped on the image and added the matching Debian timesyncd package. After a Secure Boot restart I opened Notifications and Ace Updates from the new administrator account. It reported 0.1.8 current. The clock synchronised and Valve’s bootstrap downloaded over verified HTTPS. I still need to confirm Steam on the physical Surface.

## Wi-Fi taskbar update

From desktop 0.1.8 I use **Check Ace channel**, then **Install Ace update** to install 0.1.9. I restart to load the new panel. Tapping the network icon shows the connection and its IPv4 address. I can tap an address to copy it, or open **Network settings** for the full connection controls.

## Applying desktop updates

I install 0.1.10 from 0.1.9 in Ace Updates, then restart once to load the new panel. For subsequent desktop updates I can choose **Apply now** to reload the Ace desktop while other applications stay open. If an Ace window or an active operation needs attention, the updater explains what to finish first. I can come back to Ace Updates later.

When system components need a restart, Ace Updates explains why and lets me restart or leave it until later. I can also use **Start → Power** to restart, shut down or enter standby on supported hardware. The speaker beside the clock opens the volume slider, mute button and sound settings.

## Desktop preview 0.1.11

- I can see battery charge on the taskbar and open a per-battery view with charging state and full capacity against design where the hardware reports it.
- I can scroll the speaker icon to adjust volume in 5% steps, or middle-click it to mute. The existing slider and mute button are still available by tapping the speaker.
- I can copy IPv4 and IPv6 addresses individually or copy my connection details from the network menu.
- I can pause System Monitor, sort by PID, see the filtered process count and copy selected process details.

I moved process sampling off the desktop thread and changed the process list to update existing rows. Hidden monitor and widget views skip sampling. Value-only widgets skip empty chart redraws, and a still ASCII wallpaper skips repaints while the displayed data is unchanged. The audio indicator reads level and mute together. Both network and audio icons skip redundant redraws, and a disconnected Wi-Fi radio avoids an unused access-point lookup. CPU sampling reads just the aggregate line of the kernel counters.

### Desktop preview 0.1.19

I verified a clean VM install, graphical sign-in, rejection of tampered metadata, the upgrade from 0.1.18 and the installed version after reboot. I signed the exact tested package through the Pi, checked the public HTTPS metadata with the existing Ace key and confirmed that APT offers 0.1.19. The VM's Vulkan presentation test completed on llvmpipe. The physical Surface Vulkan and Proton checks are still open. [Exact release run](https://github.com/AceMedia/ace-os/actions/runs/47280607161)

### Desktop preview 0.1.20

I tested a clean install and graphical sign-in, then upgraded from 0.1.19 with signed metadata and checked 0.1.20 after reboot. The VM also rejected a tampered release. I verified the exact package on the public HTTPS channel and checked that APT offers 0.1.20.

The release includes System Monitor's dark and light controls and the expanded Recovery diagnostics. The populated System Monitor captures are in the workflow artefacts. [Exact release run](https://github.com/AceMedia/ace-os/actions/runs/47284041790)

## IGA browser releases

The AMD64 installer builder selects a published tag that has both the official Linux x64 build and the Windows installer. It verifies the Linux asset's published byte count and SHA-256, records the exact tag and packages the Linux executable as ace-iga. To reproduce a browser version, set ACE_IGA_TAG. To reuse a verified browser archive, set ACE_IGA_RELEASE_DIR to the directory containing the archive and its iga-release.json manifest. The packager verifies the file again before extracting it. The rest of the image build still needs its Debian packages.

For an installed IGA browser, the desktop's signed Ace channel check can offer a browser-only upgrade. It runs at startup, hourly and after a network reconnect. Use Install IGA update to confirm the offered package version, then reopen the browser. Before publishing I verify the package in an installed AMD64 guest, upgrade it through the signed test archive and open a real page. I keep the browser package separate from the desktop package so I can verify and release them independently. The official IGA Linux x64 executable does not support ARM guests.
