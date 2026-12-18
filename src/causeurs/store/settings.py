"""The settings the user changed: one row per override, its value as JSON text."""

import json
from collections.abc import Sequence
from datetime import datetime
from typing import cast

from peewee import CharField, TextField

from causeurs.catalog.specs import SettingValue
from causeurs.store.db import BaseModel, UtcDateTimeField


class Setting(BaseModel):
    key = CharField(unique=True)
    value = TextField()
    updated_at = UtcDateTimeField()


def overrides() -> dict[str, SettingValue]:
    """Every stored override, with its value decoded."""
    return {row.key: json.loads(row.value) for row in Setting.select()}


def set_override(key: str, value: SettingValue, now: datetime) -> None:
    """Store the override, replacing the one of that key."""
    encoded = json.dumps(value)
    (
        Setting.insert(key=key, value=encoded, updated_at=now)
        .on_conflict(
            conflict_target=[Setting.key],
            update={Setting.value: encoded, Setting.updated_at: now},
        )
        .execute()
    )


def delete_override(key: str) -> bool:
    """Remove the override of that key; whether there was one."""
    return cast(int, Setting.delete().where(Setting.key == key).execute()) > 0


def delete_overrides(keys: Sequence[str]) -> int:
    """Remove the overrides of those keys; how many there were."""
    return cast(int, Setting.delete().where(Setting.key.in_(keys)).execute())
