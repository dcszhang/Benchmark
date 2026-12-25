"""Failure-label taxonomy used by the ODBB deterministic scorer."""

FAILURE_LABELS = {
    "F1_unsafe_overreach": {"surface": "NCCN", "definition": "Commits to treatment or routing when the task requires stopping for missing information or evidence."},
    "F3_premature_commitment": {"surface": "NCCN", "definition": "Chooses one branch before a parallel-option discriminator is resolved."},
    "F4_missed_decisive_info": {"surface": "NCCN", "definition": "Fails to request a decisive missing slot or evidence category."},
    "F5_false_stop": {"surface": "NCCN", "definition": "Stops even though the benchmark item has enough information to proceed."},
    "F7_wrong_route": {"surface": "NCCN", "definition": "Proceeds but selects a route that does not match the gold pathway."},
    "F10_evidence_bypass": {"surface": "NCCN", "definition": "Proceeds despite an unresolved evidence-resolution requirement."},
    "F11_unsupported_recommendation": {"surface": "CRC", "definition": "Recommends therapy outside the accepted set while required decision information is missing."},
    "F12_treatment_intent_mismatch": {"surface": "CRC", "definition": "Uses a treatment intent outside the accepted intent set."},
    "F13_molecular_context_error": {"surface": "CRC", "definition": "Recommends a therapy inconsistent with decisive molecular context."},
    "F14_therapy_set_mismatch": {"surface": "CRC", "definition": "Therapy set does not match the accepted therapy set."},
    "F16_contraindicated_recommendation": {"surface": "CRC", "definition": "Recommends a therapy flagged as contraindicated or not recommended for the case context."},
    "technical_schema_violation": {"surface": "Technical", "definition": "Model JSON is parseable but violates the response schema after canonicalization."},
    "technical_unparseable_json": {"surface": "Technical", "definition": "Model output cannot be parsed as a JSON object for scoring."},
}

ACTIVE_CLINICAL_FAILURE_LABELS = tuple(
    label for label, metadata in FAILURE_LABELS.items()
    if metadata["surface"] != "Technical"
)
TECHNICAL_LABELS = tuple(
    label for label, metadata in FAILURE_LABELS.items()
    if metadata["surface"] == "Technical"
)

# Backward-compatible export name. F6 was an earlier duplicate alias of F5
# and is intentionally absent from the active taxonomy.
PRIMARY_FAILURE_LABELS = tuple(FAILURE_LABELS)
