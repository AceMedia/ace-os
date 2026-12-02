#!/bin/bash
# Password and exact erase phrase arrive through the root service pipe.
set -euo pipefail
[[ $EUID == 0 && -d /sys/firmware/efi && $(uname -m) == x86_64 && $# -ge 4 ]]
device=$1 profile=$2 identity=$3 username=$4
shift 4
[[ $identity =~ ^[a-f0-9]{24}$ && $username =~ ^[a-z][a-z0-9_-]{0,30}$ ]]
IFS= read -r confirmation
[[ $confirmation == "ERASE $identity" ]]
IFS= read -r password
[[ ${#password} -ge 8 && ${#password} -le 512 && $password != *:* && $password != *$'\r'* ]]
export ACE_INSTALL_ACCOUNT="$username" ACE_INSTALL_IDENTITY="$identity"
here=$(dirname "$0")
python3 "$here/physical_targets.py" check "$device" "$identity"
# Keep the password out of the environment and process argument list.
exec /bin/bash "$here/install-to-vm-target.sh" --physical "$device" "$profile" "$@" <<<"$password"
