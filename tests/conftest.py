import pytest

from app import config, store


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    monkeypatch.setattr(config, "DB", tmp_path / "data" / "app.db")
    monkeypatch.setattr(config, "DOWNLOADS", tmp_path / "downloads")
    store.init()
