#!/bin/bash
set -euo pipefail

if [[ $# != 2 ]]; then
    echo "Usage: $0 PROTON_DIRECTORY WINDOWS_TEST_EXE" >&2
    exit 2
fi
proton_dir=$(realpath -e -- "$1")
test_exe=$(realpath -e -- "$2")
runner=${ACE_UMU_RUNNER:-umu-run}
if [[ ! -x "$proton_dir/proton" || ! -f "$test_exe" ]] || ! command -v -- "$runner" >/dev/null; then
    echo "I need a Proton build, a Windows test executable and an umu-run command." >&2
    exit 2
fi

work=$(mktemp -d -t ace-proton.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
PROTONPATH="$proton_dir" WINEPREFIX="$work/prefix" "$runner" "$test_exe"
echo "The Windows test executable exited successfully."
