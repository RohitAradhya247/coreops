"""Query parameters shared by the list endpoints, validated strictly.

Each endpoint takes ONE Pydantic model as its query (FastAPI query-parameter model) with
extra="forbid": a mistyped filter is a 422, not a filter silently ignored (which would return
wrong numbers without anyone noticing).
"""

from datetime import date
from typing import Annotated, ClassVar, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

# The 27 federative units (26 states + DF), same list as the dbt accepted_values tests.
StateCode = Literal[
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA",
    "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO",
]  # fmt: skip

OrderStatus = Literal[
    "delivered", "shipped", "canceled", "unavailable", "invoiced", "processing", "created",
    "approved",
]  # fmt: skip

# Olist ids (orders, customers, sellers, products) are 32 lowercase hex characters.
Hex32 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Category = Annotated[str, StringConstraints(min_length=1, max_length=100, pattern=r"^[a-z0-9_]+$")]

MAX_LIMIT = 500
MAX_OFFSET = 1_000_000


class StrictQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DateRangeQuery(StrictQuery):
    date_from: date | None = Field(default=None, description="First purchase date (inclusive).")
    date_to: date | None = Field(default=None, description="Last purchase date (inclusive).")

    @model_validator(mode="after")
    def _from_not_after_to(self) -> Self:
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must be on or before date_to")
        return self


class PageQuery(StrictQuery):
    """limit/offset paging and an allow-listed sort (`-field` for descending)."""

    SORTABLE: ClassVar[tuple[str, ...]] = ()
    DEFAULT_SORT: ClassVar[str] = ""

    limit: int = Field(default=50, ge=1, le=MAX_LIMIT)
    offset: int = Field(default=0, ge=0, le=MAX_OFFSET)
    sort: str | None = Field(default=None, description="A sortable field; prefix '-' for desc.")

    @field_validator("sort")
    @classmethod
    def _sort_is_allowed(cls, value: str | None) -> str | None:
        if value is not None and value.removeprefix("-") not in cls.SORTABLE:
            raise ValueError(f"sort must be one of {', '.join(cls.SORTABLE)} (optionally '-')")
        return value

    @property
    def sort_key(self) -> tuple[str, bool]:
        """(field, descending)."""
        raw = self.sort or self.DEFAULT_SORT
        return raw.removeprefix("-"), raw.startswith("-")
