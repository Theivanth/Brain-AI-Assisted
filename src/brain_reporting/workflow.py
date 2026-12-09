"""Local report assembly from supplied observations; no image model is implied."""

import json
from pathlib import Path

from .domain import required_text, validate_study


REQUIRED_SECTIONS = ("history", "current_findings", "impression")


def template_sections(template):
    sections = template.get("sections")
    if (not isinstance(sections, list) or len(sections) != len(REQUIRED_SECTIONS)
            or any(not isinstance(section, str) for section in sections)
            or set(sections) != set(REQUIRED_SECTIONS)):
        raise ValueError("template.sections must contain history, current_findings, and impression exactly once")
    return list(sections)


def consistency_flags(observations):
    """Compare observations explicitly assigned the same finding_id.

    This limited structured check is not a clinical NLP validator. Historical
    facts are deliberately excluded because interval change can be legitimate.
    """
    flags = []
    groups = {}
    for observation in observations:
        key = observation.get("finding_id")
        if key:
            groups.setdefault(key, []).append(observation)
    for key, items in groups.items():
        checks = {
            "laterality_mismatch": {item["laterality"] for item in items if item.get("laterality")},
            "negation_conflict": {item["negated"] for item in items if isinstance(item.get("negated"), bool)},
            "measurement_conflict": {
                round(item["measurement"]["value"] * (10 if item["measurement"]["unit"] == "cm" else 1), 6)
                for item in items if item.get("measurement") is not None
            },
        }
        for code, values in checks.items():
            if len(values) > 1:
                flags.append({"code": code, "finding_id": key,
                              "observation_ids": [item["id"] for item in items],
                              "requires_review": True})
    return flags


def build_draft(study, template):
    validate_study(study)
    if not isinstance(template, dict):
        raise ValueError("template must be an object")
    if template.get("modality") != study["modality"]:
        raise ValueError("template modality does not match study")
    for key in ("id", "version", "title"):
        required_text(template.get(key), f"template.{key}")
    if not isinstance(template.get("department_approved", False), bool):
        raise ValueError("template.department_approved must be boolean")
    sections = template_sections(template)
    observations = study.get("current_observations", [])
    flags = consistency_flags(observations)
    alerts = [{"observation_id": item["id"],
               "message": "Potentially critical observation: radiologist review required.",
               "status": "unverified", "evidence": item["evidence"]}
              for item in observations if item.get("urgent")]
    # No new clinical interpretation: the impression only repeats supplied text.
    impression = [item["text"] for item in observations if item.get("include_in_impression", False)]
    if not impression:
        impression = ["Impression pending radiologist review."]
    return {
        "schema_version": "1.0", "status": "unverified_draft",
        "synthetic": study.get("synthetic", False),
        "patient_id": study["patient_id"], "study_id": study["study_id"],
        "study_date": study["study_date"], "modality": study["modality"],
        "template": {
            **{key: template[key] for key in ("id", "version", "title")},
            "department_approved": template.get("department_approved", False),
            "sections": sections,
        },
        "history": study.get("history", []),
        "current_findings": observations,
        "impression": impression,
        "alerts": alerts, "consistency_flags": flags,
        "release_allowed": False,
        "limitations": [
            "Observations are supplied inputs; this scaffold does not analyze image pixels.",
            "History is supplied structured text; extraction and retrieval are not implemented.",
            "No diagnostic accuracy or clinical latency claim is made.",
            "No clinical signing or release endpoint is implemented.",
        ],
    }


def render_report(draft):
    lines = [draft["template"]["title"], "UNVERIFIED DRAFT - RADIOLOGIST REVIEW REQUIRED"]
    if draft["synthetic"]:
        lines.append("SYNTHETIC WORKFLOW DEMONSTRATION")
    if not draft["template"]["department_approved"]:
        lines.append("TEMPLATE PLACEHOLDER - DEPARTMENT APPROVAL PENDING")
    history = ["HISTORICAL INFORMATION (not current image observations)"]
    for item in draft["history"]:
        history.append(f"- [{item['id']}] {item['date']} | {item['source']}: {item['text']}")
    if not draft["history"]:
        history.append("No history supplied.")
    current_findings = ["CURRENT STUDY FINDINGS"]
    for item in draft["current_findings"]:
        current_findings.append(f"- [{item['id']}] {item['text']}")
    if not draft["current_findings"]:
        current_findings.append("No current observations supplied. This does not imply a normal examination.")
    contents = {
        "history": history,
        "current_findings": current_findings,
        "impression": ["IMPRESSION (unverified)"] + [f"- {text}" for text in draft["impression"]],
    }
    for section in template_sections(draft["template"]):
        lines += [""] + contents[section]
    if draft["alerts"]:
        lines += ["", "POTENTIALLY CRITICAL OBSERVATIONS - REVIEW REQUIRED"]
        lines += [f"- {item['observation_id']}: {item['message']}" for item in draft["alerts"]]
    if draft["consistency_flags"]:
        lines += ["", "CONSISTENCY REVIEW REQUIRED"]
        lines += [f"- {item['code']}: {item['finding_id']}" for item in draft["consistency_flags"]]
    return "\n".join(lines) + "\n"


def run_demo(input_path, output_dir, templates_dir=None):
    input_path = Path(input_path)
    study = json.loads(input_path.read_text(encoding="utf-8"))
    validate_study(study)
    if study.get("synthetic") is not True:
        raise ValueError("run_demo accepts explicitly synthetic fixtures only")
    if templates_dir is None:
        templates_dir = Path(__file__).resolve().parents[2] / "configs" / "templates"
    template_path = Path(templates_dir) / f"brain_{study['modality'].lower()}.json"
    template = json.loads(template_path.read_text(encoding="utf-8"))
    draft = build_draft(study, template)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    (output / "draft.json").write_text(json.dumps(draft, indent=2) + "\n", encoding="utf-8")
    (output / "report.txt").write_text(render_report(draft), encoding="utf-8")
    return draft
