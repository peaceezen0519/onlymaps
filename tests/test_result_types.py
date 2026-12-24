# Copyright (c) 2025 Manos Stoumpos
# Licensed under the MIT License. See LICENSE file in the project root for full license information.

"""
This module contains tests on mapping query results
that behave the same regardless of the database.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Iterator

import pytest
from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from pydantic.dataclasses import dataclass as pydantic_dataclass

from onlymaps import Database, connect

BINARY = b"\xff\x00\x01"


class Picture(BaseModel):
    """
    A model with a binary field.
    """

    id: int
    data: bytes


class WithFactory(BaseModel):
    """
    A model with a default factory.
    """

    id: int
    tags: list[str] = Field(default_factory=list)


@dataclass
class DataclassWithFactory:
    """
    A dataclass with a default factory.
    """

    id: int
    tags: list[str] = field(default_factory=list)


class WithAlias(BaseModel):
    """
    A model with field aliases.
    """

    user_id: int = Field(alias="userId")
    age: int = Field(validation_alias=AliasChoices("years", "yearsOld"))


class WithAliasGenerator(BaseModel):
    """
    A model that generates its field aliases.
    """

    model_config = ConfigDict(alias_generator=to_camel)

    user_id: int
    age: int


@pydantic_dataclass
class DataclassWithAlias:
    """
    A pydantic dataclass with a field alias.
    """

    age: int
    user_id: int = Field(alias="userId")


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


@pytest.mark.parametrize("t", [WithFactory, DataclassWithFactory])
def test_default_factory(db: Database, t: Any) -> None:
    """
    Tests whether a column can be left out if its field has a default factory.
    """
    rows = db.fetch_many(t, "SELECT 1 AS id, 0 AS x UNION SELECT 2, 0")
    assert rows == [t(id=1), t(id=2)]
    rows[0].tags.append("a")
    assert rows[1].tags == []

    row = db.fetch_one(t, """SELECT 1 AS id, '["b"]' AS tags""")
    assert row == t(id=1, tags=["b"])


@pytest.mark.parametrize("t", [WithAlias, WithAliasGenerator, DataclassWithAlias])
@pytest.mark.parametrize("column", ["user_id", "userId"])
def test_field_alias(db: Database, t: Any, column: str) -> None:
    """
    Tests whether a column can have either the name or the alias of a field.
    """
    row = db.fetch_one(t, f"SELECT 1 AS {column}, 5 AS age")
    assert isinstance(row, t)
    assert (row.user_id, row.age) == (1, 5)


def test_field_alias_in_nested_model(db: Database) -> None:
    """
    Tests whether aliases can be used by models within other types.
    """
    expected = [WithAlias(userId=1, years=5)]  # type: ignore
    for json in (
        '[{"userId": 1, "yearsOld": 5}]',
        '[{"user_id": 1, "age": 5}]',
    ):
        assert db.fetch_one(list[WithAlias], "SELECT ?", json) == expected
