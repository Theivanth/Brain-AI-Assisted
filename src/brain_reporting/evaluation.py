"""Small, transparent baseline metrics from labelled cases, separated by modality.

No thresholds, dataset size, or scores imply clinical validation. Draft lexical
agreement cannot assess clinical quality; radiologist review is still required.
"""

import math
from .voice import sensitive_tokens, tokens


def edit_distance(reference, prediction):
    previous = list(range(len(prediction) + 1))
    for i, expected in enumerate(reference, start=1):
        current = [i]
        for j, observed in enumerate(prediction, start=1):
            current.append(min(current[-1] + 1, previous[j] + 1,
                               previous[j - 1] + (expected != observed)))
        previous = current
    return previous[-1]


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _label_metrics(pairs):
    tp = fp = fn = 0
    for reference, prediction in pairs:
        expected, observed = set(reference), set(prediction)
        tp += len(expected & observed)
        fp += len(observed - expected)
        fn += len(expected - observed)
    return {
        "evaluated_cases": len(pairs), "true_positives": tp,
        "false_positives": fp, "false_negatives": fn,
        "precision": _ratio(tp, tp + fp), "recall": _ratio(tp, tp + fn),
        "f1": _ratio(2 * tp, 2 * tp + fp + fn),
    }


def _text_metrics(pairs):
    errors = reference_words = exact = 0
    for reference, prediction in pairs:
        expected, observed = tokens(reference), tokens(prediction)
        errors += edit_distance(expected, observed)
        reference_words += len(expected)
        exact += reference == prediction
    return {
        "evaluated_cases": len(pairs), "word_errors": errors,
        "reference_words": reference_words,
        "word_error_rate": _ratio(errors, reference_words),
        "exact_text_match_rate": _ratio(exact, len(pairs)),
    }


def _voice_metrics(pairs):
    result = _text_metrics(pairs)
    categories = {key: {"sequence_error_cases": 0, "reference_tokens": 0,
                        "token_edit_errors": 0}
                  for key in sensitive_tokens("")}
    for reference, prediction in pairs:
        expected, observed = sensitive_tokens(reference), sensitive_tokens(prediction)
        for key, counters in categories.items():
            counters["sequence_error_cases"] += expected[key] != observed[key]
            counters["reference_tokens"] += len(expected[key])
            counters["token_edit_errors"] += edit_distance(expected[key], observed[key])
    for values in categories.values():
        values["sequence_error_rate"] = _ratio(values["sequence_error_cases"], len(pairs))
        values["token_error_rate"] = _ratio(values["token_edit_errors"], values["reference_tokens"])
    result["categories"] = categories
    result["vocabulary_scope"] = "Limited English keyword lists, not validated terminology recognition or code-mixed ASR."
    return result


def _pairs(cases, section, reference_key, prediction_key, expected_type):
    pairs = []
    for case in cases:
        if section not in case:
            continue
        item = case[section]
        reference, prediction = item.get(reference_key), item.get(prediction_key)
        if not isinstance(reference, expected_type) or not isinstance(prediction, expected_type):
            raise ValueError(f"{section} must contain {reference_key} and {prediction_key}")
        if expected_type is list and any(not isinstance(x, str) for x in reference + prediction):
            raise ValueError(f"{section} labels/facts must be strings")
        pairs.append((reference, prediction))
    return pairs


def evaluate_cases(cases, latency_target_seconds=10.0):
    if isinstance(latency_target_seconds, bool) or not math.isfinite(latency_target_seconds) or latency_target_seconds <= 0:
        raise ValueError("latency target must be positive and finite")
    groups = {"CT": [], "MR": []}
    for case in cases:
        if case.get("modality") not in groups:
            raise ValueError("every evaluation case must specify modality CT or MR")
        groups[case["modality"]].append(case)
    result = {"schema_version": "1.0", "clinical_validation": "not_established", "modalities": {}}
    for modality, items in groups.items():
        latencies = []
        for case in items:
            if "latency_seconds" in case:
                value = case["latency_seconds"]
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                    raise ValueError("latency_seconds must be nonnegative and finite")
                latencies.append(value)
        latencies.sort()
        result["modalities"][modality] = {
            "case_count": len(items),
            "image_analysis": _label_metrics(_pairs(items, "image", "reference_labels", "predicted_labels", list)),
            "history_extraction": _label_metrics(_pairs(items, "history", "reference_facts", "predicted_facts", list)),
            "draft_lexical_agreement": _text_metrics(_pairs(items, "draft", "reference", "prediction", str)),
            "voice": _voice_metrics(_pairs(items, "voice", "reference", "prediction", str)),
            "latency": {
                "evaluated_cases": len(latencies), "target_seconds": latency_target_seconds,
                "mean_seconds": _ratio(sum(latencies), len(latencies)),
                "p95_seconds": latencies[math.ceil(.95 * len(latencies)) - 1] if latencies else None,
                "under_target_rate": _ratio(sum(x < latency_target_seconds for x in latencies), len(latencies)),
                "scope": "Caller-supplied elapsed times; distinguish full pipeline from isolated stages in experiment metadata.",
            },
        }
    return result
