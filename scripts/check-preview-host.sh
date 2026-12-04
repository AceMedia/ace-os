#!/usr/bin/env bash
# Run host-safe preview tests. Every install and recovery device is a fixture.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "${ACE_PREVIEW_TEST_DISPLAY:-}" != 1 ]]; then
    exec env ACE_PREVIEW_TEST_DISPLAY=1 xvfb-run -a -s '-screen 0 2800x2800x24' "$0"
fi
: "${DISPLAY:?Use a private X11 test display}"
tests=(mcp-stdio iga-release feedback-log netboot-edition installed-wifi hardware-profile hardware-checks monitor-idle input-settings desktop-follow-on network-panel battery-widgets store-input calendar-applet notifications files-navigation launcher-cache recovery-controls
       installer-progress installer-physical physical-targets setup-live-hub
       start-power taskbar-activity touch-layout touch-context update-activation)
for test in "${tests[@]}"; do
    printf '\n[ %s ]\n' "$test"
    python3 "prototype/tests/$test.py"
done
printf '\nHost-safe checks passed for %s\n' "$(git rev-parse HEAD)"

