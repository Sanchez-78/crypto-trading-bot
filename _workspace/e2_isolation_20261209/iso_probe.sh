#!/bin/sh
# Runs inside: unshare --pid --fork --mount --mount-proc --net --propagation private -- sh iso_probe.sh DIR
D="$1"
show() { echo "== $1"; awk '$5 ~ /^\/proc/ {print $1, $2, $5, $6, $9}' /proc/self/mountinfo; }
show "after unshare --mount-proc"
mount -t tmpfs -o size=1m,mode=000 tmpfs /opt
mount -t tmpfs -o size=1m,mode=000 tmpfs /run/systemd
mount --bind "$D" "$D"
for m in $(awk '{print $5}' /proc/self/mountinfo | sort -r -u); do
  [ "$m" = "$D" ] || mount -o remount,bind,ro "$m" 2>/dev/null || echo "remount failed: $m"
done
show "after remount loop"
echo "== rw mounts left (all):"; awk '$6 ~ /(^|,)rw(,|$)/ {print $1, $2, $5, $6}' /proc/self/mountinfo
echo "== write test /proc/sys/vm/swappiness:"; (echo 60 > /proc/sys/vm/swappiness) 2>&1 | head -1
echo "== write test /opt:"; (touch /opt/x) 2>&1 | head -1
