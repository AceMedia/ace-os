#!/bin/sh
if grep -qw 'ace.install=1' /proc/cmdline && [ -f /opt/ace-os/installer.py ]; then
    python3 /opt/ace-os/installer.py &
elif grep -qw 'ace.diagnostics=1' /proc/cmdline; then
    (cd /opt/ace-os && python3 -m desktop.diagnostics) &
elif grep -qw 'ace.recovery=1' /proc/cmdline && [ -f /opt/ace-os/recovery.py ]; then
    python3 /opt/ace-os/recovery.py &
else
    if [ -f /var/lib/ace-steam/.ace-steam-storage ] && [ ! -e "$HOME/.steam" ] && [ ! -L "$HOME/.steam" ]; then
        ln -s /var/lib/ace-steam "$HOME/.steam"
    fi
    export ACE_WINDOW_CHROME=1
    /bin/sh /opt/ace-os/ace-session.sh &
fi
