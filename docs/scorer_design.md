# Scorer Design

The ODBB scorer is a deterministic Python program. It does not use an LLM judge and does not call external APIs.

## Inputs

The scorer consumes raw model-output JSONL records. Each record identifies the surface (`nccn_structured` or `crc_case`), item ID, parse status, parsed JSON, and model name. Gold answers and item inputs are loaded from JSONL files supplied on the command line or from the repository data layout.

## Validation and Canonicalization

For each record, the scorer validates the parsed JSON against a surface-specific JSON Schema. Limited canonicalization is applied to normalize legacy-compatible field shapes and schema categories. Records that remain invalid receive a technical label and are excluded from ordinary correctness denominators.

## NCCN Scoring

NCCN structured-decision items are scored according to question type. Stop-type items compare requested missing slots or evidence categories against gold slots. Proceed-type items compare route text against accepted gold route aliases, with polarity checks for line of therapy and clinical context.

## CRC Scoring

CRC case items compare treatment intent, therapy family, specific therapy, drug class, missing information, and molecular constraints. Drug names are normalized through `crc_drug_classes.json`. Molecular conflict rules are deterministic and inspect the case payload and selected therapy text.

## Reproducibility Locks

ODBB records SHA-256 hashes for benchmark items, gold files, source manifests, workflow prompts, and release manifests. Hashes make it possible to verify that scorer outputs correspond to a fixed data archive and a fixed scorer implementation.
