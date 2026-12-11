#!/usr/bin/env python3
"""Flask Dashboard Wrapper - runs dashboard_web.py on port 5001.

Tracked in git so the deploy pipeline (which runs `git stash -u`) cannot stash
it away. The Flask venv lives OUTSIDE the repo (/opt/dashboard_venv) for the same
reason; the systemd unit cryptomaster-dashboard.service points ExecStart there.
"""
import sys
import os
import logging

logging.basicConfig(level=logging.INFO, format='[DASHBOARD] %(levelname)s: %(message)s')

sys.path.insert(0, '/opt/cryptomaster')
sys.path.insert(0, '/opt/cryptomaster/src')
os.chdir('/opt/cryptomaster')

from src.services.dashboard_web import app

if __name__ == '__main__':
    # SEC-01: the shared validator defaults to loopback and refuses to create a
    # non-loopback listener unless enforced auth and a token are both present.
    from src.services.dashboard_auth import resolve_bind_host
    host = resolve_bind_host()
    port = int(os.getenv("DASHBOARD_PORT", "5001"))
    app.run(host=host, port=port, debug=False, use_reloader=False)
