import glob, os
ROOT = r"C:/Projects/CryptoMaster_srv"
LOG = r"C:/Projects/_pytest_watch/watch4.log"
def _state():
    out = []
    for f in sorted(glob.glob(ROOT + "/src/runtime/*.sqlite*") + glob.glob(ROOT + "/local_learning_storage/*.sqlite*") + glob.glob(ROOT + "/data/*") + glob.glob(ROOT + "/server_local_backups/*.json")):
        try:
            st = os.stat(f); out.append((f, st.st_size, st.st_mtime_ns))
        except OSError:
            pass
    return out
_last = None
def pytest_sessionstart(session):
    global _last; _last = _state()
    open(LOG, "w").close()
def pytest_runtest_teardown(item, nextitem):
    global _last
    cur = _state()
    if cur != _last:
        a, b = dict((x[0], x[1:]) for x in _last), dict((x[0], x[1:]) for x in cur)
        ch = [k for k in set(a) | set(b) if a.get(k) != b.get(k)]
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(f"{item.nodeid} -> {ch}\n")
    _last = cur
