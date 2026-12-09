#!/bin/sh
# Runs inside: unshare --pid --fork --mount --net --propagation private -- sh iso_probe2.sh DIR
set -e
D="$1"
umount -l /proc
mount -t proc -o ro,nosuid,nodev,noexec proc /proc
mount -t tmpfs -o size=1m,mode=000 tmpfs /opt
mount -t tmpfs -o size=1m,mode=000 tmpfs /run/systemd
mount --bind "$D" "$D"
for m in $(awk '{print $5}' /proc/self/mountinfo | sort -r -u); do
  [ "$m" = "$D" ] || mount -o remount,bind,ro "$m" 2>/dev/null || echo "remount failed: $m"
done
echo "== /proc mounts:"; awk '$5 ~ /^\/proc/ {print $1, $2, $5, $6, $9}' /proc/self/mountinfo
echo "== rw mounts left:"; awk '$6 ~ /(^|,)rw(,|$)/ {print $1, $2, $5, $6}' /proc/self/mountinfo
echo "== pid 1 here: $(cat /proc/1/comm) self=$$ nprocs=$(ls -d /proc/[0-9]* | wc -l)"
(echo 60 > /proc/sys/vm/swappiness) 2>&1 | head -1 || true
