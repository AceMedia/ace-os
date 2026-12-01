# Signed Ace desktop updates

I publish the desktop as the `ace-os-desktop` Debian package. Images with the channel enabled check it shortly after desktop startup and during the existing hourly check. A new signed version appears in Notifications. I open **Ace Updates**, check the offered version and choose **Install Ace update**. Restarting loads the installed desktop code. The package owns the Python desktop modules under `/opt/ace-os/desktop`. User settings and game data live separately.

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
