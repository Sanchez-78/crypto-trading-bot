#!/usr/bin/env python3
"""Prepare pinned full-connectome artifacts outside the application checkout.

No dependencies are installed. ``plan`` is read-only and never accesses network.
Example: python scripts/prepare_stonkfly_data.py prepare --artifact-root C:\\Temp\\cryptomaster-male-cns-v1
Run preparation on a build host with sufficient memory, not in the trading loop.
The resulting data/ and package/stonkfly/ are distinct from a bot or service.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.services.stonkfly.artifacts import preparation_plan, prepare_artifacts, verify_prepared


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan", help="Describe pinned inputs and resource needs, without download")
    for name in ("prepare", "verify"):
        command = commands.add_parser(name)
        command.add_argument("--artifact-root", required=True, type=Path,
                             help="Absolute, dedicated directory outside every Git checkout")
    args = parser.parse_args(argv)
    try:
        result = preparation_plan() if args.command == "plan" else (
            prepare_artifacts(args.artifact_root) if args.command == "prepare" else verify_prepared(args.artifact_root)
        )
        print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
        return 0
    except Exception as exc:
        # No environment, credentials, response body or arbitrary dependency message.
        print(json.dumps({"verified": False, "error_type": type(exc).__name__}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
