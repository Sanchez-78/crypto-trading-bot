import os

BASE_SYMBOLS = ["BTCUSDT", "ETHUSDT", "ADAUSDT", "BNBUSDT", "DOTUSDT", "SOLUSDT", "XRPUSDT"]


def get_active_symbols(top_n=0) -> list[str]:
    """Returns the fixed symbol set: BTC, ETH, ADA, BNB, DOT, SOL, XRP.

    Dynamic altcoin discovery removed — concentrates learning data on a fixed
    set of liquid, high-volume pairs instead of spreading trades across many
    symbol×regime combinations where most never converge.
    """
    return list(BASE_SYMBOLS)


def paper_link_symbols() -> tuple[str, ...]:
    """2026-12-16 PAPER-only LINK pilot (Codex PAPER_LINK_24H). DOT is excluded
    by its 1-tick spread (>15 bps); LINK adds candidate supply. Default off."""
    if (os.getenv("PAPER_LINK_FEED_ENABLED") == "1"
            and os.getenv("TRADING_MODE", "").lower() in ("paper_train", "paper_live")):
        return ("LINKUSDT",)
    return ()


def get_market_symbols() -> list[str]:
    """Price-feed symbol set: the fixed set plus any PAPER-only pilot symbols."""
    return [*get_active_symbols(), *paper_link_symbols()]


if __name__ == "__main__":
    print(get_active_symbols())
