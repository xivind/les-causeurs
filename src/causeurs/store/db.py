"""The database connection and the base model every table shares."""

from datetime import UTC, datetime

from peewee import AutoField, DateTimeField, Model, SqliteDatabase

database = SqliteDatabase(None)


class UtcDateTimeField(DateTimeField):
    """A timezone-aware datetime, stored as UTC ISO 8601 text that sorts correctly."""

    field_type = "TEXT"

    def db_value(self, value: datetime | None) -> str | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime; use a timezone-aware UTC datetime")
        return value.astimezone(UTC).isoformat(timespec="microseconds")

    def python_value(self, value: str | None) -> datetime | None:
        return None if value is None else datetime.fromisoformat(value)


class BaseModel(Model):
    id = AutoField()

    class Meta:
        database = database
