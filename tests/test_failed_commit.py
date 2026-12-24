# Copyright (c) 2025 Manos Stoumpos
# Licensed under the MIT License. See LICENSE file in the project root for full license information.

"""
This module tests what happens after a commit has failed. It only
needs SQLite, where deferred constraints are checked on commit.
"""

import asyncio
import sqlite3
from pathlib import Path

import pytest

from onlymaps import connect
from onlymaps.asyncio import connect as async_connect

SETUP = [
    "PRAGMA foreign_keys = ON",
    "CREATE TABLE parent (id INTEGER PRIMARY KEY)",
    "CREATE TABLE child (parent_id INTEGER"
    " REFERENCES parent (id) DEFERRABLE INITIALLY DEFERRED)",
]


@pytest.mark.parametrize("pooling", [False, True])
def test_connection_on_failed_commit(tmp_path: Path, pooling: bool) -> None:
    """
    Tests whether a connection can still be used after a commit has failed.
    """
    conn_str = f"sqlite:///{tmp_path / 'db'}"
    database = (
        connect(conn_str, pooling=True, max_pool_size=1)
        if pooling
        else connect(conn_str)
    )
    with database as db:
        for sql in SETUP:
            db.exec(sql)

        with pytest.raises(sqlite3.IntegrityError):
            db.exec("INSERT INTO child VALUES (99)")

        db.exec("INSERT INTO parent VALUES (1)")
        assert db.fetch_many(int, "SELECT id FROM parent") == [1]
        assert db.fetch_many(int, "SELECT parent_id FROM child") == []


def test_async_connection_on_failed_commit(tmp_path: Path) -> None:
    """
    Tests whether an async connection can still be used after a commit has failed.
    """

    async def run() -> None:
        async with async_connect(f"sqlite:///{tmp_path / 'db'}") as db:
            for sql in SETUP:
                await db.exec(sql)

            with pytest.raises(sqlite3.IntegrityError):
                await db.exec("INSERT INTO child VALUES (99)")

            await db.exec("INSERT INTO parent VALUES (1)")
            assert await db.fetch_many(int, "SELECT id FROM parent") == [1]

    asyncio.run(run())
