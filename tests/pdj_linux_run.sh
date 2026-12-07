#!/bin/sh
# Phase-3b server test runner (Codex protocol, _workspace/2026-12-04_codex_decision_phase3_plan.md §2).
# Usage on the server, from the directory holding the copied files:  sh pdj_linux_run.sh
# - private mktemp dir /tmp/pdj_test_XXXX (0700), test copies only, no access to the bot's data or code
# - own PID + mount namespace with a private /proc; /opt and /run/systemd hidden by empty tmpfs mounts
# - nice/ionice/prlimit/timeout limits; signals only to own children; afterwards only the verified own dir
#   is removed. The host is only read before/after: is-active, MainPID, ExecMainStartTimestampMonotonic.
set -eu
SRC=$(cd "$(dirname "$0")" && pwd)
before=$(systemctl show -p ActiveState,MainPID,ExecMainStartTimestampMonotonic cryptomaster | tr '\n' ' ')
D=$(mktemp -d /tmp/pdj_test_XXXX)
chmod 700 "$D"
case "$D" in /tmp/pdj_test_*) ;; *) echo "refusing: $D"; exit 2;; esac
for f in pdj_export.py pdj_linux_copy.py pdj_dbwatch.py pdj_linux_selftest.py; do cp "$SRC/$f" "$D/"; done
rc=0
unshare --pid --fork --mount --mount-proc --propagation private -- sh -c "
  mount -t tmpfs -o size=1m,mode=000 tmpfs /opt &&
  mount -t tmpfs -o size=1m,mode=000 tmpfs /run/systemd &&
  cd '$D' &&
  exec nice -n 19 ionice -c3 prlimit --as=2000000000 --cpu=900 --fsize=500000000 \
       timeout -s KILL 900 python3 -I pdj_linux_selftest.py" || rc=$?
after=$(systemctl show -p ActiveState,MainPID,ExecMainStartTimestampMonotonic cryptomaster | tr '\n' ' ')
case "$D" in /tmp/pdj_test_*) rm -rf -- "$D";; esac
echo "HOST before: $before"
echo "HOST after:  $after"
[ "$before" = "$after" ] || { echo "HOST CHANGED"; exit 3; }
exit $rc
