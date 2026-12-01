#!/bin/sh
# Keep the Ace workspace available for the lifetime of the current X session.
set -u
trap 'exit 0' HUP INT TERM
while xset q >/dev/null 2>&1; do
    if [ -s "$HOME/.config/ace-os/layout" ]; then
        app=shell
    else
        app=setup
    fi
    if /usr/bin/python3 "/opt/ace-os/$app.py"; then
        exit 0
    fi
    sleep 1
done
