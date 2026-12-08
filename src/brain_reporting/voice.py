"""Reviewable text-edit transactions, to be connected to a local ASR engine.

Speech recognition is not implemented. Every changed transcript requires an
explicit human confirmation; vocabulary heuristics are informational only.
"""

import hashlib
import re


ANATOMICAL_TERMS = frozenset({
    "brain", "cerebral", "cerebellar", "cerebellum", "frontal", "parietal",
    "temporal", "occipital", "thalamus", "thalamic", "ventricle", "ventricles",
    "ventricular", "basal", "ganglia", "pons", "pontine", "brainstem",
    "midbrain", "medulla", "subdural", "epidural", "subarachnoid",
    "intraventricular", "intraparenchymal", "hemisphere", "hemispheres",
})
LATERALITY = frozenset({"left", "right", "bilateral", "midline", "ipsilateral", "contralateral"})
NEGATION = frozenset({"no", "not", "without", "absent", "absence", "negative", "denies", "neither", "nor"})
NUMBER_WORDS = frozenset({"zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "point"})


def tokens(text):
    return re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+", text.lower(), flags=re.UNICODE)


def sensitive_tokens(text):
    words = tokens(text)
    return {
        "laterality": [word for word in words if word in LATERALITY],
        "numbers": [word for word in words if re.fullmatch(r"\d+(?:\.\d+)?", word) or word in NUMBER_WORDS or word in {"mm", "cm", "millimeter", "millimeters", "centimeter", "centimeters"}],
        "anatomical_terms": [word for word in words if word in ANATOMICAL_TERMS],
        "negation": [word for word in words if word in NEGATION],
    }


def text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def propose_edit(before, after):
    if not isinstance(before, str) or not isinstance(after, str):
        raise ValueError("before and after must be strings")
    first, second = sensitive_tokens(before), sensitive_tokens(after)
    risks = [key for key in first if first[key] != second[key]]
    changed = before != after
    return {
        "before": before, "after": after, "base_sha256": text_hash(before),
        "after_sha256": text_hash(after), "changed": changed,
        "requires_confirmation": changed,
        "risk_categories": risks,
        "sensitive_changes": {key: {"before": first[key], "after": second[key]} for key in risks},
        "status": "pending_confirmation" if changed else "unchanged",
        "limitation": "Rule-based vocabulary checks; not validated ASR or clinical semantic analysis.",
    }


def apply_edit(current_text, proposal, confirmed_by=None):
    if text_hash(current_text) != proposal.get("base_sha256") or current_text != proposal.get("before"):
        raise ValueError("stale edit: report text changed since this proposal")
    if text_hash(proposal["after"]) != proposal.get("after_sha256"):
        raise ValueError("proposal content changed; generate a new proposal")
    changed = current_text != proposal["after"]
    if changed and (not isinstance(confirmed_by, str) or not confirmed_by.strip()):
        raise ValueError("changed text requires explicit reviewer confirmation")
    return {
        "text": proposal["after"], "before_sha256": text_hash(current_text),
        "after_sha256": proposal["after_sha256"],
        "confirmed_by": confirmed_by if changed else None,
        "status": "confirmed_edit" if changed else "unchanged",
        "report_status": "unverified_draft", "release_allowed": False,
        "risk_categories": propose_edit(current_text, proposal["after"])["risk_categories"],
    }
