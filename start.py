"""Canonical launcher; importing it in a spawned worker has no side effects."""


def run():
    import sys
    import os
    import traceback
    from pathlib import Path
    from dotenv import load_dotenv

    # Load .env before importing the core, only in the canonical parent process.
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)

    print("[START] START.PY BOOTING...")

    # =========================
    # FIX PYTHON PATH
    # =========================
    sys.path.append(os.getcwd())

    print("[PATH] ROOT FILES:", os.listdir())

    if os.path.exists("src"):
        print("[PATH] SRC:", os.listdir("src"))

    if os.path.exists("src/services"):
        print("[PATH] SERVICES:", os.listdir("src/services"))

    # =========================
    # FAIL-CLOSED TRADING-ENV GUARD
    # Preserve the canonical startup validation before importing trading state.
    # =========================
    from src.services.trading_env_guard import validate_trading_env, InvalidTradingEnvError

    try:
        validate_trading_env()
    except InvalidTradingEnvError as e:
        print(f"[FATAL] {e}")
        sys.exit(3)

    # =========================
    # SAFE START
    # =========================
    try:
        print("[IMPORT] IMPORTING MAIN...")
        from bot2.main import main

        print("[START] STARTING MAIN...")
        main()

    except Exception as e:
        print("[ERROR] CRASH DETECTED:")
        print(e)
        traceback.print_exc()


if __name__ == "__main__":
    run()
