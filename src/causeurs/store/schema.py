"""Every table, in creation order."""

from peewee import Model

from causeurs.store.agents import Agent
from causeurs.store.evolution import AgentChange
from causeurs.store.salon import (
    ArcState,
    Invitation,
    Mention,
    Message,
    Reaction,
    Report,
    Salon,
    SalonEvent,
    TokenUsage,
)
from causeurs.store.settings import Setting
from causeurs.store.streams import StreamEntry

ALL_TABLES: list[type[Model]] = [
    Agent,
    Salon,
    Invitation,
    Message,
    Mention,
    Reaction,
    SalonEvent,
    TokenUsage,
    StreamEntry,
    Report,
    Setting,
    ArcState,
    AgentChange,
]
