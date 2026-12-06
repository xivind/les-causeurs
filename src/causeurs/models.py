"""The data models, stored with Peewee. Datetimes are timezone-aware UTC."""

from datetime import UTC, datetime
from enum import StrEnum

from peewee import (
    AutoField,
    BooleanField,
    CharField,
    DateTimeField,
    FloatField,
    ForeignKeyField,
    IntegerField,
    Model,
    SqliteDatabase,
    TextField,
)

from causeurs.settings import (
    AGENT_MAX_TOKENS,
    AGENT_TEMPERATURE,
    AGENT_TOKEN_CAP,
    ROOM_TOKEN_CAP,
)

database = SqliteDatabase(None)


class Mode(StrEnum):
    FREE_FLOOR = "free_floor"
    TOWN_HALL = "town_hall"
    CHAIR_LED = "chair_led"


class SalonState(StrEnum):
    RUNNING = "running"
    RUNNING_UNATTENDED = "running_unattended"
    PAUSED = "paused"
    CLOSED = "closed"


class AgentState(StrEnum):
    LISTENING = "listening"
    COMPOSING = "composing"
    SPENT = "spent"


class UsageKind(StrEnum):
    SPEAKING = "speaking"
    LISTENING = "listening"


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


class Agent(BaseModel):
    name = CharField()
    role = CharField(default="")
    company = CharField(default="")
    politeness = IntegerField(default=5)
    intensity = IntegerField(default=5)
    verbosity = IntegerField(default=5)
    curiosity = IntegerField(default=5)
    contrarianism = IntegerField(default=5)
    knowledge = TextField(default="")
    positions = TextField(default="")
    model = CharField()
    temperature = FloatField(default=AGENT_TEMPERATURE)
    max_tokens = IntegerField(default=AGENT_MAX_TOKENS)
    reasoning_effort = CharField(default="")
    token_cap = IntegerField(default=AGENT_TOKEN_CAP)
    created_at = UtcDateTimeField()


class Salon(BaseModel):
    topic = TextField(default="")
    mode = CharField(default=Mode.FREE_FLOOR.value)
    state = CharField(default=SalonState.PAUSED.value)
    token_cap = IntegerField(default=ROOM_TOKEN_CAP)
    beat = IntegerField(default=0)
    floor_agent = ForeignKeyField(Agent, null=True, on_delete="SET NULL")
    created_at = UtcDateTimeField()


class Invitation(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    agent = ForeignKeyField(Agent, on_delete="CASCADE")
    snoozed = BooleanField(default=False)
    state = CharField(default=AgentState.LISTENING.value)
    hand_raised_at = UtcDateTimeField(null=True)
    last_picked_beat = IntegerField(default=0)

    class Meta:
        indexes = ((("salon", "agent"), True),)


class Message(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    seq = IntegerField()
    author = ForeignKeyField(Agent)
    text = TextField()
    quote_seq = IntegerField(null=True)
    beat = IntegerField()
    created_at = UtcDateTimeField()

    class Meta:
        indexes = ((("salon", "seq"), True),)


class Mention(BaseModel):
    message = ForeignKeyField(Message, on_delete="CASCADE")
    agent = ForeignKeyField(Agent, on_delete="CASCADE")


class Reaction(BaseModel):
    message = ForeignKeyField(Message, on_delete="CASCADE")
    author = ForeignKeyField(Agent)
    emoji = CharField()
    created_at = UtcDateTimeField()

    class Meta:
        indexes = ((("message", "author", "emoji"), True),)


class RoomEvent(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    seq = IntegerField()
    kind = CharField()
    payload = TextField()
    created_at = UtcDateTimeField()

    class Meta:
        indexes = ((("salon", "seq"), True),)


class TokenUsage(BaseModel):
    salon = ForeignKeyField(Salon, on_delete="CASCADE")
    agent = ForeignKeyField(Agent, on_delete="CASCADE")
    kind = CharField()
    prompt_tokens = IntegerField()
    completion_tokens = IntegerField()
    created_at = UtcDateTimeField()


MODELS = [Agent, Salon, Invitation, Message, Mention, Reaction, RoomEvent, TokenUsage]
