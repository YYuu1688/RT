from __future__ import annotations

import sqlite3

import pytest

from core.db_client import DBClient


@pytest.mark.unit
def test_db_client_fetches_sqlite_rows_as_dicts():
    connection = sqlite3.connect(":memory:")
    client = DBClient(connection=connection)
    client.execute("CREATE TABLE supplier (id INTEGER PRIMARY KEY, name TEXT)")
    client.execute("INSERT INTO supplier (id, name) VALUES (?, ?)", (1, "测试供应商"))

    assert client.get_placeholder() == "?"
    assert client.fetch_one("SELECT id, name FROM supplier WHERE id = ?", (1,)) == {
        "id": 1,
        "name": "测试供应商",
    }
    assert client.fetch_value("SELECT COUNT(*) FROM supplier") == 1

    client.close()
