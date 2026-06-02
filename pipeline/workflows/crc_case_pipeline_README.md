# CRC Case Pipeline

This workflow summarizes the colorectal-cancer case-report extraction path used
for the CRC case-based surface of SMTB.

## Scope

The pipeline collects colorectal-cancer case reports, filters candidate cases,
extracts structured clinical details, converts the extracted records into a
tabular review format, and prepares case records for downstream benchmark
construction.

## Public Workflow

1. Collect candidate PubMed abstracts for colorectal-cancer case reports.
2. Filter and inspect candidate reports for clinical specificity.
3. Extract structured case details from selected full-text records.
4. Convert extracted case objects into CSV and JSON-compatible records.
5. Apply benchmark scoring contracts and deterministic quality checks before
   using cases as SMTB case-based items.

## Scripts

- `pipeline/scripts/crc_case/extract_crc_abstracts.py`
- `pipeline/scripts/crc_case/extract_all_cases_final_parallel.py`
- `pipeline/scripts/crc_case/convert_to_csv_format.py`

The public copy omits raw HTML, extracted case records, validation outputs, and
local run logs.
