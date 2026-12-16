#!/bin/bash
# Disposable GitHub-hosted VM only. No hooks into the developer's user service.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
pkg=$(realpath "$1")
unit=robot-station-desktop.service
tmp=$(mktemp -d)
mkdir -p "$tmp/outputs"
printf 'fixture\n' > "$tmp/outputs/keep.txt"
version=$(dpkg-deb -f "$pkg" Version)
dpkg-deb -R "$pkg" "$tmp/old"
sed -i "s/^Version:.*/Version: $version~test1/" "$tmp/old/DEBIAN/control"
dpkg-deb --root-owner-group -Zgzip -z1 -b "$tmp/old" "$tmp/old.deb"
check() {
  systemctl is-enabled --quiet "$unit"
  systemctl is-active --quiet "$unit"
  robot-station status
  test "$(dpkg-query -W -f='${Version}' robot-station)" = "$1"
  curl --noproxy '*' -fsS http://127.0.0.1:18081/healthz | grep -q '"control": false'
}
sudo dpkg -i "$pkg"
check "$version"
sudo systemctl stop "$unit"
if systemctl is-active --quiet "$unit"; then exit 1; fi
sudo systemctl start "$unit"
check "$version"
sudo dpkg -i "$tmp/old.deb"
check "$version~test1"
sudo dpkg -i "$pkg"
check "$version"
sudo dpkg --remove robot-station
if systemctl is-active --quiet "$unit"; then exit 1; fi
test ! -e /usr/bin/robot-station
test ! -e /usr/lib/robot-station/desktop.py
grep -qx fixture "$tmp/outputs/keep.txt"
