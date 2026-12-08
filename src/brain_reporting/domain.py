"""Validated data contracts for a local, unverified reporting draft."""

from datetime import datetime


def required_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def iso_date(value, field):
    required_text(value, field)
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO 8601 date or datetime") from exc
    return value


def validate_study(study):
    """Reject ambiguous links rather than silently attaching unrelated evidence."""
    if not isinstance(study, dict):
        raise ValueError("study must be an object")
    for key in ("patient_id", "study_id"):
        required_text(study.get(key), key)
    if study.get("modality") not in ("CT", "MR"):
        raise ValueError("modality must be CT or MR")
    iso_date(study.get("study_date"), "study_date")
    seen = set()
    for item in study.get("history", []):
        if item.get("patient_id") != study["patient_id"]:
            raise ValueError("history patient link does not match the current study")
        if item.get("target_study_id") != study["study_id"]:
            raise ValueError("history target study link does not match the current study")
        identifier = required_text(item.get("id"), "history.id")
        if identifier in seen:
            raise ValueError("history ids must be unique")
        seen.add(identifier)
        required_text(item.get("source"), "history.source")
        required_text(item.get("text"), "history.text")
        iso_date(item.get("date"), "history.date")
    observation_ids = set()
    for item in study.get("current_observations", []):
        identifier = required_text(item.get("id"), "observation.id")
        if identifier in observation_ids:
            raise ValueError("observation ids must be unique")
        observation_ids.add(identifier)
        required_text(item.get("text"), "observation.text")
        if item.get("study_id") != study["study_id"]:
            raise ValueError("current observation study link does not match")
        if item.get("laterality") not in (None, "left", "right", "bilateral", "midline", "none"):
            raise ValueError("invalid observation laterality")
        evidence = item.get("evidence", [])
        if not isinstance(evidence, list) or not evidence:
            raise ValueError("each current observation requires image evidence references")
        for reference in evidence:
            required_text(reference.get("series_uid"), "evidence.series_uid")
            required_text(reference.get("sop_instance_uid"), "evidence.sop_instance_uid")
        if not isinstance(item.get("urgent", False), bool):
            raise ValueError("observation.urgent must be boolean")
        measurement = item.get("measurement")
        if measurement is not None:
            if isinstance(measurement.get("value"), bool) or not isinstance(measurement.get("value"), (int, float)):
                raise ValueError("measurement.value must be numeric")
            if measurement["value"] < 0:
                raise ValueError("measurement.value must be nonnegative")
            if measurement.get("unit") not in ("mm", "cm"):
                raise ValueError("measurement.unit must be mm or cm")
    return study
