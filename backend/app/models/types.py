"""Shared SQLAlchemy types for string enums stored in VARCHAR columns.

The Alembic schema defines ``resume_scans.status`` and ``applications.status``
as ``VARCHAR(20)``.  Using SQLAlchemy's native ``Enum`` type makes PostgreSQL
bind parameters as ``::scanstatus`` / ``::applicationstatus``, which fails
because those PostgreSQL enum types do not exist.  This type stores the enum
value (for example ``"pending"``) and accepts legacy rows that used the member
name (for example ``"PENDING"``).
"""
from enum import Enum
from typing import Type

from sqlalchemy import String, TypeDecorator


class EnumValueType(TypeDecorator):
    """Store a Python string enum as VARCHAR, tolerating legacy casing."""

    impl = String(20)
    cache_ok = True
    enum_cls: Type[Enum]

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, Enum):
            return value.value
        return str(value).lower()

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, self.enum_cls):
            return value
        return self.enum_cls(str(value).lower())
