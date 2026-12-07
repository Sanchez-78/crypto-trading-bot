"""Render the research timer calendars from T0 (design rev. 16 §B Kalendář; plan 3b). Writes into --out only;
installing the units is a separate, reviewed takeover step (phase 4).

  python pdj_render_units.py --T0 <unix> --templates systemd/research --out <dir>
"""
from __future__ import annotations

import argparse
import datetime as dt
import os

DAY = 86_400


def calendars(T0: float) -> dict:
    """Start one minute inside each window; finalize 10 min after period_end (T_end + 3 h)."""
    t_end = T0 + 50 * DAY

    def cal(ts: float) -> str:
        return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return {"@TRAIN_CALENDAR@": cal(T0 + 21 * DAY + 3600 + 60),
            "@FINAL_CALENDAR@": cal(t_end + 2 * 3600 + 5 * 60 + 60),
            "@FINALIZE_CALENDAR@": cal(t_end + 3 * 3600 + 10 * 60)}


def render(T0: float, templates: str, out: str) -> list:
    if T0 % DAY != 0:
        raise SystemExit("T0 must be 00:00 UTC")
    os.makedirs(out, exist_ok=False)
    subs = calendars(T0)
    written = []
    for name in sorted(os.listdir(templates)):
        if not name.startswith("cryptomaster-research-"):
            continue
        with open(os.path.join(templates, name), encoding="utf-8") as fh:
            text = fh.read()
        for k, v in subs.items():
            text = text.replace(k, v)
        if "@" in text.split("[Timer]")[-1] and name.endswith(".timer"):
            raise SystemExit("unrendered placeholder in " + name)
        with open(os.path.join(out, name), "x", encoding="utf-8") as fh:
            fh.write(text)
        written.append(name)
    return written


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--T0", type=float, required=True)
    ap.add_argument("--templates", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    print("\n".join(render(a.T0, a.templates, a.out)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
