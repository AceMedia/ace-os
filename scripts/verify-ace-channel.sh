#!/bin/bash
# Verify the signed index and exact tested desktop package over HTTPS.
set -euo pipefail
if [[ $# != 4 ]]; then
    echo "Usage: $0 HTTPS_CHANNEL TRUSTED_KEYRING VERSION TESTED_PACKAGE_SHA256" >&2
    exit 2
fi
base=${1%/}
keyring=$(realpath -e "$2")
version=$3
expected=$4
[[ "$base" == https://* && "$expected" =~ ^[a-f0-9]{64}$ ]]
dpkg --validate-version "$version"

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
fetch() {
    curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https'         --retry 2 --connect-timeout 10 --max-time 60 "$base/$1" --output "$work/$2"
}
verify_digest() {
    printf '%s  %s\n' "$1" "$work/$2" | sha256sum --check --status
}

fetch dists/preview/InRelease InRelease
gpgv --keyring "$keyring" --output "$work/Release" "$work/InRelease"
index=dists/preview/main/binary-amd64
index_digest=$(awk '
    /^SHA256:$/ { signed = 1; next }
    /^[^[:space:]]/ { signed = 0 }
    signed && $3 == "main/binary-amd64/Packages.gz" { print $1 }
' "$work/Release")
[[ "$index_digest" =~ ^[a-f0-9]{64}$ ]]
fetch "$index/by-hash/SHA256/$index_digest" Packages.gz
verify_digest "$index_digest" Packages.gz
gzip -dc "$work/Packages.gz" >"$work/Packages"

filename="pool/main/ace-os-desktop_${version}_all.deb"
published=$(awk -v target="$filename" '
    BEGIN { RS = ""; FS = "\n" }
    {
        found = 0
        checksum = ""
        for (i = 1; i <= NF; i++) {
            if ($i == "Filename: " target) found = 1
            if ($i ~ /^SHA256: /) checksum = substr($i, 9)
        }
        if (found) print checksum
    }
' "$work/Packages")
if [[ "$published" != "$expected" ]]; then
    echo "The signed index does not match the tested package for $version" >&2
    exit 1
fi
fetch "$filename" desktop.deb
verify_digest "$expected" desktop.deb
[[ $(dpkg-deb -f "$work/desktop.deb" Version) == "$version" ]]
printf 'Verified signed HTTPS index and ace-os-desktop %s (%s)\n' "$version" "$expected"
