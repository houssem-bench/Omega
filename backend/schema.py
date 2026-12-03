"""What pass 2 may return. Every word comes from the shared schema."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from backend.onto.shared import CLASSES, RELATIONS
from backend.onto.shared.values import STATUSES, VALUES

Predicate = Literal[tuple(["type", *RELATIONS, "ageAtEvent", *VALUES])]
StatedBy = Literal["participant", "practitioner", "extraction"]  # "reasoner" is for the reasoner only
Status = Literal[tuple(STATUSES)]
Source = Literal["questionnaire", "notes_intake", "session_02", "session_03"]
TYPES = ["Event", *CLASSES]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EntityX(Strict):
    id: str
    label: str


class StatementX(Strict):
    subject: str
    predicate: Predicate
    object: str
    statedBy: StatedBy
    status: Status
    source: Source
    quote_fr: str
    quote_en: str


class WithdrawalX(StatementX):
    """An earlier fact that a new session shows is no longer true."""
    reason: str


class Extraction(Strict):
    central_core: str
    symptom_onset: str
    entities: list[EntityX]
    statements: list[StatementX]


class Update(Strict):
    central_core: str
    entities: list[EntityX]
    statements: list[StatementX]
    withdrawals: list[WithdrawalX]
