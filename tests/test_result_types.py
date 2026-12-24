# Copyright (c) 2025 Manos Stoumpos
# Licensed under the MIT License. See LICENSE file in the project root for full license information.

"""
This module contains tests on mapping query results
that behave the same regardless of the database.
"""

from datetime import date
from decimal import Decimal
from typing import Any, Iterator

import pytest
from pydantic import BaseModel

from onlymaps import Database, connect

BINARY = b"\xff\x00\x01"


class Picture(BaseModel):
    """
    A model with a binary field.
    """

    id: int
    data: bytes


@pytest.fixture
def db() -> Iterator[Database]:
    """
    Yields a connection to an in-memory SQLite database.
    """
    with connect("sqlite:///:memory:") as conn:
        yield conn


@pytest.mark.parametrize(
    "t, sql, expected",
    [
        (bytes, "SELECT ?", BINARY),
        (bytes | None, "SELECT ?", BINARY),
        (tuple[int, bytes], "SELECT 1, ?", (1, BINARY)),
        (list[bytes], "SELECT x'fe', ?", [b"\xfe", BINARY]),
        (set[bytes], "SELECT x'fe', ?", {b"\xfe", BINARY}),
        (dict[str, bytes], "SELECT x'fe' AS a, ? AS b", {"a": b"\xfe", "b": BINARY}),
        (dict, "SELECT 1 AS id, ? AS data", {"id": 1, "data": BINARY}),
        (Picture, "SELECT 1 AS id, ? AS data", Picture(id=1, data=BINARY)),
    ],
)
def test_binary_values(db: Database, t: Any, sql: str, expected: Any) -> None:
    """
    Tests whether bytes that are not valid text can be fetched.
    """
    assert db.fetch_one(t, sql, BINARY) == expected
    assert db.fetch_many(t, sql, BINARY) == [expected]


def test_nested_values_are_mapped_as_before(db: Database) -> None:
    """
    Tests whether values other than bytes are still converted.
    """
    sql = """SELECT '{"1": [{"id": 5, "data": "abc"}]}'"""
    result = db.fetch_one(dict[str, list[Picture]], sql)
    assert result == {"1": [Picture(id=5, data=b"abc")]}

    row = db.fetch_one(tuple[date, Decimal], "SELECT '2024-01-02', '0.10'")
    assert row == (date(2024, 1, 2), Decimal("0.10"))
