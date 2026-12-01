# Show the Ace welcome once per interactive shell, including non-login terminals.
case $- in
    *i*)
        if [ -z "${ace_terminal_welcomed:-}" ] && [ -t 1 ] &&
            [ "${TERM:-dumb}" != dumb ] && [ -x /usr/bin/ace-info ]; then
            ace_terminal_welcomed=1
            /usr/bin/ace-info || :
        fi
        ;;
esac
