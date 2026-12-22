#!/usr/bin/env bash
set -euo pipefail

REPO="GregoryPletnev/dn"

need() {
    command -v "$1" >/dev/null 2>&1 || {
        echo "error: '$1' is required" >&2
        exit 1
    }
}

need curl
need dpkg
need apt-get

arch="$(dpkg --print-architecture)"
case "$arch" in
    amd64|arm64) ;;
    *)
        echo "error: unsupported Debian architecture: $arch" >&2
        exit 1
        ;;
esac

tmp="$(mktemp -d)"
chmod 755 "$tmp"          # apt reads the package as its own user
trap 'rm -rf "$tmp"' EXIT

deb="$tmp/dn-datanavigator.deb"
url="https://github.com/$REPO/releases/latest/download/dn-datanavigator_latest_$arch.deb"

echo "Downloading DN - DataNavigator for Debian/Ubuntu ($arch)..."
curl -fL "$url" -o "$deb"

sudo_cmd=()
if [[ "$(id -u)" != "0" ]]; then
    need sudo
    sudo_cmd=(sudo)
fi

echo "Installing DN - DataNavigator..."
# apt, not dpkg -i: it brings the tools dn calls (archives, SFTP, SQLite,
# LocalSend over HTTPS) along
"${sudo_cmd[@]}" apt-get update
"${sudo_cmd[@]}" apt-get install -y "$deb"

echo "Done. Run: dn"
