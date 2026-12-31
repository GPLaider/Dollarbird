#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# The entire entry point is parsed before main is called, also when piped into sh.
set -eu
umask 077
PATH=/usr/bin:/usr/sbin:/bin:/sbin
export PATH

fail() {
    printf '%s\n' "Dollarbird: $*" >&2
    exit 1
}

get_checked() {
    filename=$1
    expected=$2
    dest=$work/$filename
    case "$source" in
        local)
            cp "$checkout/payload/$filename" "$dest" || fail "Cannot read $filename"
            ;;
        loopback)
            curl -qfsS --noproxy 127.0.0.1 --proto '=http' --max-filesize 4194304 \
                --connect-timeout 10 --max-time 90 -o "$dest" \
                "http://127.0.0.1:$port/payload/$filename" || fail "Cannot fetch $filename"
            ;;
        github)
            curl -qfsSL --proto '=https' --proto-redir '=https' --retry 2 \
                --connect-timeout 15 --max-time 120 --max-filesize 4194304 \
                -o "$dest" "https://raw.githubusercontent.com/GPLaider/Dollarbird/$revision/payload/$filename" \
                || fail "Cannot fetch $filename"
            ;;
    esac
    printf '%s  %s\n' "$expected" "$dest" | sha256sum -c - >/dev/null \
        || fail "SHA-256 mismatch for $filename. No payload was run."
}

main() {
    [ "$(id -u)" != 0 ] || fail 'Run as a normal user, without sudo. Only system changes use sudo.'
    source=github
    case "${1-}" in
        --local)
            source=local
            checkout=$(CDPATH='' cd -P "$(dirname "$0")" && pwd)
            shift
            ;;
        --local-http)
            source=loopback
            port=${2-}
            case "$port" in ''|*[!0-9]*) fail 'Expected a numeric localhost port';; esac
            [ "$port" -ge 1 ] && [ "$port" -le 65535 ] || fail 'Invalid port'
            shift 2
            ;;
    esac
    [ "$source" = local ] || command -v curl >/dev/null || fail 'curl is required'
    command -v sha256sum >/dev/null || fail 'sha256sum is required'
    [ -x /usr/bin/python3 ] || fail 'Python 3.9+ is required (/usr/bin/python3)'
    /usr/bin/python3 -I -S -B -c 'import sys; sys.exit(sys.version_info < (3, 9))' \
        || fail 'Python 3.9+ is required'
    work=$(mktemp -d /tmp/dollarbird.XXXXXXXXXX) || fail 'Cannot create temporary directory'
    trap 'rm -rf -- "$work"' 0
    trap 'exit 129' HUP
    trap 'exit 130' INT
    trap 'exit 143' TERM
    mkdir "$work/assets"

    # BEGIN PIN (tools/pin.py)
    revision=1f33281b2adbcb467bc5113a4be5f39abc6a12c2
    get_checked storage.py 5635a8c84b78b477da7b037729a53855d4681782b10820255d3867a048907b0b
    get_checked detect.py 4e7b2179e776fd649f5111c46c90d621bdbc6a4ae8209505d1e1cabd8a2ea8c8
    get_checked boot.py 4d18989e789e675f737313145147675339004c2f6771a0b189a93e44a5e74832
    get_checked system.py 9e3781e049e6e56f74571b27c7778629bc92ddb5a07295f6b62cabd602abff6e
    get_checked desktop.py d8dd885805b1e4d890e1bce91c94c353bb30a4dd6d442fb9a13230608f72fc3f
    get_checked cli.py 46d0e41b082ed6a045449a9532651b1952c33c4834fd9427b3893c4f42b1e9f6
    get_checked assets/dollarbird-neon.png f5cc70297796d44e7b0c27f7e0eb6ef2c0c248385c456ca251e1b79b6afe8a1c
    get_checked assets/watermark.png 121df5dcb5ad9d0e41322b1cb9673cd3c1314c52b29176809bc453dc80e9da4f
    # END PIN

    /usr/bin/python3 -I -S -B "$work/cli.py" "$@" </dev/null
}

main "$@"
