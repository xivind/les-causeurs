"""How a route reaches the app's services."""

from fastapi import Request

from causeurs.services.agents import AgentService
from causeurs.services.gate import Gate
from causeurs.services.model_check import ModelCheck
from causeurs.services.salons import SalonService
from causeurs.services.settings import SettingsService


def agent_service(request: Request) -> AgentService:
    service: AgentService = request.app.state.parts.agents
    return service


def salon_service(request: Request) -> SalonService:
    service: SalonService = request.app.state.parts.salons
    return service


def settings_service(request: Request) -> SettingsService:
    service: SettingsService = request.app.state.parts.settings
    return service


def model_check(request: Request) -> ModelCheck:
    check: ModelCheck = request.app.state.parts.models
    return check


def gate_of(request: Request) -> Gate:
    gate: Gate = request.app.state.parts.gate
    return gate
