"""Paper and live history, including tenant prefixes, cannot share cache rows."""
from unittest.mock import Mock

import pytest

from tests.test_firebase_quota import FakeDB, FakeCollection, FakeSnapshot
from src.services import firebase_client as fc


class MemoryCache:
    def __init__(self):
        self.rows = {}

    def get(self, key):
        return self.rows.get(key)

    def set(self, key, value, **_):
        self.rows[key] = value


@pytest.fixture
def scoped_history(monkeypatch):
    monkeypatch.setattr(fc, "PREFIX", "")
    monkeypatch.setattr(fc, "_CACHE_ENABLED", True)
    monkeypatch.setattr(fc, "_MEMORY_CACHE", MemoryCache())
    monkeypatch.setattr(fc, "_PERSISTENT_CACHE", MemoryCache())
    monkeypatch.setattr(fc, "_HISTORY_CACHE", {"ts": 0, "limit": 0, "data": []})
    monkeypatch.setattr(fc, "_can_read", lambda *_: (True, 0, 50000))
    monkeypatch.setattr(fc, "_record_read", Mock())
    monkeypatch.setattr(fc, "db", FakeDB(collections={
        name: FakeCollection(docs=[FakeSnapshot({"id": name, "timestamp": 1}, name)])
        for name in ("trades", "trades_paper", "tenant_trades_paper")
    }))


def test_history_caches_are_scoped_by_mode_and_prefix(monkeypatch, scoped_history):
    monkeypatch.setenv("TRADING_MODE", "paper_train")
    assert fc.load_history(1)[0]["id"] == "trades_paper"
    monkeypatch.setenv("TRADING_MODE", "live_real")
    assert fc.load_history(1)[0]["id"] == "trades"
    monkeypatch.setenv("TRADING_MODE", "paper_live")
    monkeypatch.setattr(fc, "PREFIX", "tenant_")
    assert fc.load_history(1)[0]["id"] == "tenant_trades_paper"


def test_quota_failure_does_not_return_history_from_another_mode(monkeypatch, scoped_history):
    monkeypatch.setenv("TRADING_MODE", "paper_train")
    assert fc.load_history(1)
    monkeypatch.setenv("TRADING_MODE", "live_real")
    monkeypatch.setattr(fc, "_can_read", lambda *_: (False, 50000, 50000))
    assert fc.load_history(1) == []
