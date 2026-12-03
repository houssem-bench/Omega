"""Shapes of the data that pass 2 must return. Extra fields are refused."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

Category = Literal["Symptom", "Emotion", "Cognition", "Behaviour", "Context", "Resource", "LifeEvent"]
Level = Literal["Archaic", "Affective", "Symbolic", "Cognitive", "Identity"]
Status = Literal["ReportedFact", "ReasonableInference", "ClinicalHypothesis", "Uncertain"]
Relation = Literal["maintains", "triggers", "protectsAgainst", "supports", "linkedTo"]
Source = Literal["questionnaire", "notes_intake", "session_02", "session_03"]
Strength = Literal[1, 2, 3]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NodeX(Strict):
    id: str
    category: Category
    label: str
    quote_fr: str
    quote_en: str
    source: Source
    status: Status
    levels: list[Level]
    strength: Strength
    date: str


class LinkX(Strict):
    source_id: str
    target_id: str
    relation: Relation
    strength: Strength
    status: Status
    source: Source


class Extraction(Strict):
    """Pass 2 after P1."""
    central_core: str
    symptom_onset: str
    nodes: list[NodeX]
    links: list[LinkX]


class NodeChange(Strict):
    id: str
    change: Literal["strengthened", "weakened", "removed"]
    strength: Strength
    reason: str
    quote_fr: str
    quote_en: str
    source: Source


class LinkChange(Strict):
    source_id: str
    target_id: str
    relation: Relation
    change: Literal["strengthened", "weakened", "removed"]
    strength: Strength
    reason: str


class Update(Strict):
    """Pass 2 after P4: only what changed."""
    central_core: str
    added_nodes: list[NodeX]
    added_links: list[LinkX]
    node_changes: list[NodeChange]
    link_changes: list[LinkChange]
