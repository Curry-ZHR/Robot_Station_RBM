#!/bin/bash
# Exercise real dpkg and maintainer scripts without access to the host package DB,
# service manager, network, home directories or devices. Ubuntu with merged /usr.
set -euo pipefail
[[ $(id -u) != 0 ]] || { echo 'Run without sudo' >&2; exit 1; }
pkg=$(realpath "$1")
test "$(dpkg-deb -f "$pkg" Package)" = robot-station
base=$(mktemp -d)
root="$base/root"
mkdir -p "$base"/{upper,work} "$root"/{usr,run,etc/systemd/system,var/lib/dpkg/{info,updates,triggers},var/log,tmp,dev,proc,home/test/outputs}
cp /var/lib/dpkg/status "$root/var/lib/dpkg/status"
cp /var/lib/dpkg/info/*.list "$root/var/lib/dpkg/info/"
mkdir -p "$base"/upper/{lib/systemd/system,bin,share/{doc,applications,icons/hicolor/scalable/apps}}
cp /etc/os-release "$root/etc/os-release"
printf 'root:x:0:0:root:/root:/bin/bash\n' > "$root/etc/passwd"
printf 'root:x:0:\n' > "$root/etc/group"
for d in bin sbin lib lib64; do ln -s usr/$d "$root/$d"; done
cp "$pkg" "$root/current.deb"
dpkg-deb -R "$pkg" "$base/old"
sed -i 's/^Version:.*/&~fixture1/' "$base/old/DEBIAN/control"
dpkg-deb --root-owner-group -Zgzip -z1 -b "$base/old" "$root/old.deb"
unshare -Urmpnf -- bash -euo pipefail -c '
  cd "$1"
  mount --make-rprivate /
  mount -t overlay overlay -o lowerdir=/usr,upperdir="$PWD"/upper,workdir="$PWD"/work root/usr
  for f in null zero random urandom; do
    touch root/dev/$f
    mount --bind "/dev/$f" "root/dev/$f"
  done
  exec chroot root /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C HOME=/root /bin/bash -euo pipefail
' test "$base" <<'CHROOT'
unit=robot-station-desktop.service
test ! -e /run/systemd/system
test ! -e /usr/bin/robot-station
echo preserved > /home/test/outputs/sample.txt
dpkg -i /current.deb
test -L /etc/systemd/system/multi-user.target.wants/$unit
test -x /usr/bin/robot-station
test -f /usr/lib/robot-station/desktop.py
dpkg -i /old.deb
dpkg-query -W robot-station | grep fixture1
dpkg -i /current.deb
test -L /etc/systemd/system/multi-user.target.wants/$unit
dpkg --remove robot-station
test ! -e /usr/bin/robot-station
test ! -f /lib/systemd/system/$unit
dpkg --purge robot-station
test ! -L /etc/systemd/system/multi-user.target.wants/$unit
grep -qx preserved /home/test/outputs/sample.txt
echo "PASS: isolated install, enablement, downgrade/upgrade fixture, removal, purge, preservation"
CHROOT
