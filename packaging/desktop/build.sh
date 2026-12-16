#!/bin/bash
# Rebuild only the committed tree. Never collect files from the deployment directory.
set -euo pipefail
export LC_ALL=C TZ=UTC
umask 022
cd "$(git rev-parse --show-toplevel)"
rev=$(git rev-parse HEAD)
export SOURCE_DATE_EPOCH=$(git log -1 --format=%ct "$rev")
out=$(realpath -m "${1:-dist}")
mkdir -p "$out"
tmp=$(mktemp -d)
# mktemp is a private staging area, retained for inspection on failure.
root="$tmp/pkg"
src="$tmp/source"
mkdir -p "$root/DEBIAN" "$src"
git archive "$rev" apps integrations/sonic scripts run.sh stop.sh LICENSE packaging/desktop ':(exclude)apps/.gitignore' | tar -xf - -C "$src"
cd "$src"
p=packaging/desktop
version=$(cat "$p/VERSION")
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
app="$root/usr/lib/robot-station"
doc="$root/usr/share/doc/robot-station"
mkdir -p "$app" "$doc"
install -m644 "$p/desktop.py" "$p/VERSION" "$app/"
cp -r "$p/web" "$app/"
# The desktop handler only serves web/ and apps/static. Developer sources are separate.
mkdir -p "$app/developer"
cp -r apps integrations scripts run.sh stop.sh LICENSE "$app/developer/"
# Keep the original unmodified UI in developer/apps; mark the installed desktop copy.
python3 -ISB - "$app/web" "$version" <<'PY'
from pathlib import Path
import sys
js = Path(sys.argv[1]) / "console.js"
source = Path("apps/static/console.js").read_text()
for old, new in [
    ("preview: new URLSearchParams(location.search).get('preview') === '1'", "preview: true"),
    ("if(action==='preview')await switchPreview();", "if(action==='preview')location.assign('/');"),
    ("退出界面预演", "返回桌面首页"),
    ("退出预演后恢复真实连接状态。", "桌面版不连接设备。"),
    ("Ubuntu · RTX 4070", "Desktop · 离线预演"),
    ("CONSOLE v1.0", "DESKTOP " + sys.argv[2]),
]:
    if source.count(old) != 1:
        raise SystemExit(f"Desktop integration needs review: {old}")
    source = source.replace(old, new)
js.write_text(source)
PY
install -m644 LICENSE "$doc/copyright"
install -m644 "$p/GUIDE.md" "$doc/"
printf '%s\n' "$rev" > "$doc/COMMIT"
install -Dm755 "$p/robot-station" "$root/usr/bin/robot-station"
install -Dm644 "$p/robot-station.desktop" "$root/usr/share/applications/robot-station.desktop"
install -Dm644 "$p/web/icon.svg" "$root/usr/share/icons/hicolor/scalable/apps/robot-station.svg"
install -Dm644 "$p/robot-station-desktop.service" "$root/lib/systemd/system/robot-station-desktop.service"
install -m755 "$p/postinst" "$p/prerm" "$p/postrm" "$root/DEBIAN/"
find "$root" -type d -exec chmod 755 {} +
find "$root" -type f ! -perm /111 -exec chmod 644 {} +
find "$root" -type f -perm /111 -exec chmod 755 {} +
if find "$root" -type l -print | grep .; then exit 1; fi
cd "$root"
find usr lib -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums
cat >DEBIAN/control <<CONTROL
Package: robot-station
Version: $version
Section: science
Priority: optional
Architecture: amd64
Maintainer: Robot Station RBM <Curry-ZHR@users.noreply.github.com>
Homepage: https://github.com/Curry-ZHR/Robot_Station_RBM
Depends: python3 (>= 3.10), systemd, init-system-helpers
Recommends: xdg-utils, libnotify-bin
Installed-Size: $(du -sk usr lib | awk '{s+=$1} END{print s}')
Description: Robot Station G1 offline desktop console
 Local diagnostics, browser-based rehearsal and synchronized MP4 review.
 Includes application sources. No robot control, weights or third-party runtimes.
CONTROL
find . -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
name=robot-station_${version}_amd64.deb
dpkg-deb --root-owner-group -Zxz -z5 --build "$root" "$out/$name"
cd "$out"
sha256sum "$name" > SHA256SUMS
cat SHA256SUMS
