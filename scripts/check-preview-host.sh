#!/usr/bin/env bash
# Run host-safe preview tests. Every install and recovery device is a fixture.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -z "${DISPLAY:-}" ]]; then
    exec xvfb-run -a -s '-screen 0 2800x2800x24' "$0"
fi
tests=(installed-wifi hardware-profile input-settings network-panel recovery-controls
       installer-progress installer-physical physical-targets setup-live-hub
       start-power touch-layout touch-context update-activation)
for test in "${tests[@]}"; do
    printf '\n[ %s ]\n' "$test"
    python3 "prototype/tests/$test.py"
done
printf '\nHost-safe checks passed for %s\n' "$(git rev-parse HEAD)"

