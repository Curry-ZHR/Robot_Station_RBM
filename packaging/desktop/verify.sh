#!/bin/bash
set -euo pipefail
pkg=$(realpath "$1")
root=$(mktemp -d)
dpkg-deb --extract "$pkg" "$root"
dpkg-deb --control "$pkg" "$root/DEBIAN"
test "$(dpkg-deb -f "$pkg" Package)" = robot-station
test "$(dpkg-deb -f "$pkg" Architecture)" = amd64
(cd "$root" && md5sum --quiet -c DEBIAN/md5sums)
for f in postinst prerm postrm; do sh -n "$root/DEBIAN/$f"; done
if command -v desktop-file-validate >/dev/null; then
  desktop-file-validate "$root/usr/share/applications/robot-station.desktop"
fi
/usr/bin/python3 -ISB packaging/desktop/test.py "$root"
