#!/busybox sh
# Experimental exitrd used only by the opt-in, disposable Mini VM.
set -u
bb=/busybox
[ "$$" = 1 ] || exit 2
if [ -c /dev/ttyS0 ]; then
    exec >/dev/ttyS0 2>&1
fi
echo 'Ace exitrd QA: entered shutdown root.'
"$bb" mount -o remount,rw / || :
"$bb" mkdir -p /oldrun
# Move the backing tmpfs away from the old root before unmounting the overlay.
if "$bb" grep -q ' /oldroot/run ' /proc/mounts; then
    "$bb" mount --move /oldroot/run /oldrun || :
fi
# Remove the old root and its child mounts deepest first, including any
# copies of /dev, /proc and /sys. We keep the exitrd's own API filesystems.
"$bb" awk '$2 == "/oldroot" || index($2, "/oldroot/") == 1 {
    print length($2), $2
}' /proc/mounts | "$bb" sort -rn | while read -r length mountpoint; do
    "$bb" timeout 5 "$bb" umount "$mountpoint" || :
done
loop=$("$bb" cat /ace-live-loop 2>/dev/null || :)
case "$loop" in
    /dev/loop[0-9]*)
        if "$bb" losetup "$loop" >/dev/null 2>&1; then
            "$bb" losetup -d "$loop" || :
        fi
        ;;
esac
if "$bb" grep -q ' /oldrun/live/medium ' /proc/mounts; then
    "$bb" timeout 5 "$bb" umount /oldrun/live/medium || :
fi
if [ -n "$loop" ] && ! "$bb" losetup "$loop" >/dev/null 2>&1 &&
    ! "$bb" grep -Eq ' (/oldroot|/oldrun/live/medium)(/| )' /proc/mounts; then
    echo 'Ace exitrd QA: live root, medium and backing loop released.'
else
    echo 'Ace exitrd QA: live storage cleanup incomplete.'
    "$bb" grep -E ' (/oldroot|/oldrun/live/medium)(/| )' /proc/mounts || :
    "$bb" losetup -a || :
fi
"$bb" sync
action=${1:-poweroff}
case "$action" in
    reboot|halt|poweroff) exec "$bb" "$action" -f ;;
    *) exec "$bb" poweroff -f ;;
esac
