#!/bin/bash
# Build a signed archive in a new directory. Keep the signing key off the web server.
set -euo pipefail
out=$(realpath -m "$1")
key=$2
shift 2
[[ $# -gt 0 && ! -e "$out" ]]
packages=()
for item in "$@"; do
    item=$(realpath -e "$item")
    [[ $(dpkg-deb -f "$item" Package) == ace-os-desktop ]]
    packages+=("$item")
done
mkdir -- "$out"
cd "$out"
mkdir -p pool/main dists/preview/main/binary-amd64
for item in "${packages[@]}"; do
    version=$(dpkg-deb -f "$item" Version)
    dpkg --validate-version "$version"
    install -m644 "$item" "pool/main/ace-os-desktop_${version}_all.deb"
done
index=dists/preview/main/binary-amd64/Packages
dpkg-scanpackages --multiversion pool/main /dev/null >"$index"
gzip -n -k "$index"
release=$(mktemp)
trap 'rm -f -- "$release"' EXIT
printf 'Valid-Until: %s\n' "$(date -Ru -d '+7 days')" >"$release"
apt-ftparchive -o APT::FTPArchive::Release::Origin=AceMedia \
    -o APT::FTPArchive::Release::Label='Ace AIO OS' \
    -o APT::FTPArchive::Release::Suite=preview \
    -o APT::FTPArchive::Release::Codename=preview \
    -o APT::FTPArchive::Release::Architectures=amd64 \
    -o APT::FTPArchive::Release::Components=main \
    release dists/preview >>"$release"
signing=(--batch --local-user "$key" --digest-algo SHA256)
if [[ -n ${ACE_SIGNING_PASSPHRASE_FILE:-} ]]; then
    signing+=(--pinentry-mode loopback --passphrase-file "$ACE_SIGNING_PASSPHRASE_FILE")
fi
gpg "${signing[@]}" --clearsign --output dists/preview/InRelease "$release"
gpg --batch --export "$key" >ace-preview-keyring.gpg
