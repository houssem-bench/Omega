"""Value lists of the shared schema, weakest to strongest where order matters."""
VALUES = {
    "intensity": ["mild", "moderate", "severe"],
    "frequency": ["rarely", "sometimes", "often", "constantly"],
    "quality": ["good", "fair", "poor"],
    "duration": ["short", "normal", "long"],
    "polarity": ["burden", "resource", "neutral"],
}
BANDS = ["band_5_9", "band_10_14", "band_15_19", "band_20_24", "band_25_plus"]  # no band under 5
PERIODS = ["childhood", "adolescence", "adulthood"]
STATED_BY = ["participant", "practitioner", "extraction", "reasoner"]
STATUSES = ["ReportedFact", "ReasonableInference", "ClinicalHypothesis", "Uncertain"]  # strongest first
STATUS_WEIGHT = {"ReportedFact": 1.0, "ReasonableInference": 0.7, "ClinicalHypothesis": 0.4, "Uncertain": 0.2}


def weakest(statuses: list[str]) -> str:
    return max(statuses, key=STATUSES.index)


def stronger(a: str, b: str) -> bool:
    return STATUSES.index(a) < STATUSES.index(b)


def band_of(age: int) -> str | None:
    """Used only to spot onset conflicts. The stored bands come from the rules."""
    if age < 5:
        return None
    return BANDS[0] if age < 10 else BANDS[1] if age < 15 else BANDS[2] if age < 20 else BANDS[3] if age < 25 else BANDS[4]


def period_of(age: int) -> str:
    return PERIODS[0] if age < 15 else PERIODS[1] if age < 20 else PERIODS[2]
