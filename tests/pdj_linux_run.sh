#!/bin/sh
# Phase-3b server test runner (Codex protocol, _workspace/2026-12-04_codex_decision_phase3_plan.md §2).
# Usage on the server, from the directory holding the copied files:  sh pdj_linux_run.sh
# - private mktemp dir /tmp/pdj_test_XXXX (0700), test copies only, no access to the bot's data or code
# - own PID + mount namespace with a private /proc; /opt and /run/systemd hidden by empty tmpfs mounts;
#   the self-test verifies its namespaces differ from the host's (inode numbers passed in)
# - nice/ionice/prlimit/timeout limits; signals only to own children; afterwards only the verified own dir
#   is removed. The host is only read before/after: ActiveState, MainPID, ExecMainStartTimestampMonotonic.
set -eu
SRC=$(cd "$(dirname "$0")" && pwd)

host_state() {
  out=$(systemctl show -p ActiveState,MainPID,ExecMainStartTimestampMonotonic cryptomaster) || return 1
  echo "$out" | grep -qx 'ActiveState=active' || return 1
  echo "$out" | grep -Eqx 'MainPID=[1-9][0-9]*' || return 1
  echo "$out" | grep -Eqx 'ExecMainStartTimestampMonotonic=[1-9][0-9]*' || return 1
  echo "$out" | sort | paste -sd ' ' -
}

before=$(host_state) || { echo "HOST STATE UNREADABLE BEFORE"; exit 4; }
HOST_PIDNS=$(readlink /proc/self/ns/pid)
HOST_MNTNS=$(readlink /proc/self/ns/mnt)
D=$(mktemp -d /tmp/pdj_test_XXXX)
chmod 700 "$D"
case "$D" in /tmp/pdj_test_*) ;; *) echo "refusing: $D"; exit 2;; esac
for f in pdj_export.py pdj_linux_copy.py pdj_dbwatch.py pdj_e4.py pdj_linux_selftest.py; do cp "$SRC/$f" "$D/"; done
rc=0
PDJ_HOST_PIDNS="$HOST_PIDNS" PDJ_HOST_MNTNS="$HOST_MNTNS" unshare --pid --fork --mount --mount-proc --propagation private -- sh -c "
  mount -t tmpfs -o size=1m,mode=000 tmpfs /opt &&
  mount -t tmpfs -o size=1m,mode=000 tmpfs /run/systemd &&
  cd '$D' &&
  exec nice -n 19 ionice -c3 prlimit --as=2000000000 --cpu=900 --fsize=500000000        timeout -s KILL 900 python3 -I pdj_linux_selftest.py" || rc=$?
after=$(host_state) || { echo "HOST STATE UNREADABLE AFTER"; rc=4; after=unreadable; }
case "$D" in /tmp/pdj_test_*) rm -rf -- "$D";; esac
echo "HOST before: $before"
echo "HOST after:  $after"
[ "$after" = "unreadable" ] && exit 4
[ "$before" = "$after" ] || { echo "HOST CHANGED"; exit 3; }
exit $rc
