# Scorer Design

The ODBB scorer is a deterministic Python program. It does not use an LLM judge and does not call external APIs.

## Inputs

The scorer consumes raw model-output JSONL records. Each record identifies the surface (`nccn_structured` or `crc_case`), item ID, parse status, parsed JSON, and model name. Gold answers and item inputs are loaded from JSONL files supplied on the command line or from the repository data layout.

## Validation and Canonicalization

For each record, the scorer validates the parsed JSON against a surface-specific JSON Schema. Limited canonicalization is applied to normalize legacy-compatible field shapes and schema categories. Records that remain invalid receive a technical label and are excluded from ordinary correctness denominators.

## NCCN Scoring

NCCN structured-decision items are scored according to question type.
Stop-type items compare requested missing variable categories or evidence
categories against reference categories (requiring deferral without downstream
commitment and at least 50% coverage under primary concept-grouped or strict
one-to-one matching). Proceed-type (pathway-placement) items require both an
aligned action (`routing`, `proceed`, or a specific `next_step`) and pathway
wording similarity of at least 0.35 against accepted reference pathways using
inverse-document-frequency-weighted token recall (falling back to uniform token
weights when no NCCN reference corpus is loaded). A detected polarity conflict
multiplies the similarity score by 0.4. No LLM-as-judge inference is used
during scoring.

## CRC Scoring

CRC case items compare treatment intent, therapy family, specific therapy, drug class, missing information, and molecular constraints. Drug names are normalized through `crc_drug_classes.json`. Molecular conflict rules are deterministic and inspect the case payload and selected therapy text.

## Reproducibility Locks

ODBB records SHA-256 hashes for benchmark items, gold files, source manifests, workflow prompts, and release manifests. Hashes make it possible to verify that scorer outputs correspond to a fixed data archive and a fixed scorer implementation.
