#!/bin/bash
# Provision a local account inside the mounted installation root.
set -euo pipefail
if (( EUID != 0 || $# < 2 || $# > 4 )); then
    echo "Usage (as root): $0 target-root username [groups] [locked|password]" >&2
    exit 2
fi
target=$1
name=$2
groups=${3:-}
mode=${4:-locked}
[[ "$name" =~ ^[a-z][a-z0-9_-]{0,30}$ ]]
[[ "$mode" == locked || "$mode" == password ]]
[[ -d "$target/etc" && ! -e "$target/home/$name" && ! -L "$target/home/$name" ]]
if [[ "$mode" == password ]]; then
    IFS= read -r password
    [[ -n "$password" && "$password" != *:* ]]
fi
options=()
if [[ -n "$groups" ]]; then options=(--groups "$groups"); fi
# Populate the skeleton first so a folder-creation failure cannot leave an account behind.
for folder in Desktop Documents Downloads Music Pictures Public Templates Videos; do
    install -d -m755 "$target/etc/skel/$folder"
done
chroot "$target" useradd --create-home --user-group --shell /bin/bash "${options[@]}" "$name"
if [[ "$mode" == password ]]; then
    if ! printf '%s:%s\n' "$name" "$password" | chroot "$target" chpasswd; then
        chroot "$target" userdel --remove "$name"
        exit 1
    fi
    unset password
fi
