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
    package=$(dpkg-deb -f "$item" Package)
    arch=$(dpkg-deb -f "$item" Architecture)
    case "$package:$arch" in
        ace-os-desktop:all|ace-os-media:all|ace-iga:amd64|systemd-timesyncd:amd64) ;;
        *) echo "Unexpected package: $package ($arch)" >&2; exit 1 ;;
    esac
    packages+=("$item")
done
previous=${ACE_PREVIOUS_CHANNEL:-}
if [[ -n "$previous" ]]; then
    previous=$(realpath -e "$previous")
fi
stage=$(mktemp -d "$(dirname "$out")/.ace-channel.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
cd "$stage"
mkdir -p pool/main dists/preview/main/binary-amd64
for item in "${packages[@]}"; do
    version=$(dpkg-deb -f "$item" Version)
    dpkg --validate-version "$version"
    package=$(dpkg-deb -f "$item" Package)
    arch=$(dpkg-deb -f "$item" Architecture)
    destination="pool/main/${package}_${version}_${arch}.deb"
    if [[ -n "$previous" && -f "$previous/$destination" ]] && ! cmp -s "$item" "$previous/$destination"; then
        echo "Refusing to replace published package bytes for $destination" >&2
        exit 1
    fi
    if [[ -f "$destination" ]]; then
        if ! cmp -s "$item" "$destination"; then
            echo "Conflicting package bytes for $destination" >&2
            exit 1
        fi
        continue
    fi
    install -m644 "$item" "$destination"
done
index=dists/preview/main/binary-amd64/Packages
dpkg-scanpackages --multiversion pool/main /dev/null >"$index"
gzip -n -k "$index"
release="$stage/.release"
printf 'Acquire-By-Hash: yes\nValid-Until: %s\n' "$(date -Ru -d '+7 days')" >"$release"
apt-ftparchive -o APT::FTPArchive::Release::Origin=AceMedia \
    -o APT::FTPArchive::Release::Label='Ace AIO OS' \
    -o APT::FTPArchive::Release::Suite=preview \
    -o APT::FTPArchive::Release::Codename=preview \
    -o APT::FTPArchive::Release::Architectures=amd64 \
    -o APT::FTPArchive::Release::Components=main \
    release dists/preview >>"$release"
# Keep compressed and uncompressed indexes addressable by their signed digests.
for algorithm in SHA256 SHA512; do
    paths="$(dirname "$index")/by-hash/$algorithm"
    mkdir -p "$paths"
    prior="$previous/$(dirname "$index")/by-hash/$algorithm"
    if [[ -n "$previous" && -d "$prior" ]]; then
        for source in "$prior"/*; do
            [[ -f "$source" && ! -L "$source" ]] || continue
            name=$(basename "$source")
            digest=$("${algorithm,,}sum" "$source")
            [[ "$name" == "${digest%% *}" ]] || continue
            install -m644 "$source" "$paths/$name"
        done
    fi
    for source in "$index" "$index.gz"; do
        checksum=$("${algorithm,,}sum" "$source")
        install -m644 "$source" "$paths/${checksum%% *}"
    done
done
signing=(--batch --local-user "$key" --digest-algo SHA256)
if [[ -n ${ACE_SIGNING_PASSPHRASE_FILE:-} ]]; then
    signing+=(--pinentry-mode loopback --passphrase-file "$ACE_SIGNING_PASSPHRASE_FILE")
elif [[ ! -t 2 ]]; then
    signing+=(--pinentry-mode error)
fi
gpg "${signing[@]}" --clearsign --output dists/preview/InRelease "$release"
gpg --batch --export "$key" >ace-preview-keyring.gpg

# Publish the staging directory only after its signature can be checked.
gpgv --keyring "$stage/ace-preview-keyring.gpg" dists/preview/InRelease
rm -f -- "$release"
chmod 755 "$stage"
cd "$(dirname "$out")"
mv -T --no-clobber -- "$stage" "$out"
test ! -e "$stage"
