#!/bin/sh
# E2 isolation self-test after run 5 (2026-12-10): real import of market_stream + journal in the replay
# isolation with /opt = the run's own opt_sandbox. Private mktemp dir only; no cgroup, no service touched.
# usage: sh selftest_opt_sandbox.sh <staging dir with pdj_e2.py, pdj_e2_replay.py, MANIFEST.sha256, art/*.py>
set -eu
S="$1"
T=$(mktemp -d /tmp/pdj_selftest.XXXXXX)
cp "$S/pdj_e2.py" "$S/pdj_e2_replay.py" "$S/MANIFEST.sha256" "$T/"
mkdir "$T/art"; cp "$S"/art/*.py "$T/art/"
opt_before=$(ls -A /opt | sha256sum | cut -c1-16); opt_stat_before=$(stat -c '%i %Y' /opt)
touch "$T/hb"; ( while [ -e "$T/hb" ]; do touch "$T/hb" 2>/dev/null || true; sleep 1; done ) &
HB=$!
cd "$T"
python3 -I pdj_e2.py step code "$T/code.json" "$T/hb" /opt/cryptomaster "$T/art" "$T/MANIFEST.sha256"
echo "CODE $(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d["code_files"])' "$T/code.json")"
rc=0
python3 -I pdj_e2.py step replay "$T/probe.json" "$T/hb" import_probe 1 0 "$T/code" none "$T/MANIFEST.sha256" '{}' || rc=$?
echo "PROBE_RC $rc"
[ -f "$T/probe.json" ] && cat "$T/probe.json" && echo
rm -f "$T/hb"; wait $HB 2>/dev/null || true
echo "OPT_LIST_SAME $( [ "$opt_before" = "$(ls -A /opt | sha256sum | cut -c1-16)" ] && echo yes || echo NO)"
echo "OPT_STAT_SAME $( [ "$opt_stat_before" = "$(stat -c '%i %Y' /opt)" ] && echo yes || echo NO)"
echo "HOST_MOUNTS_LEFT $(grep -c pdj_selftest /proc/self/mountinfo || true)"
cd /; rm -rf "$T"; echo "CLEANED $( [ -e "$T" ] && echo NO || echo yes)"
