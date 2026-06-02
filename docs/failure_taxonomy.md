# Failure Taxonomy

ODBB uses deterministic failure labels to make incorrect model behavior auditable without an LLM judge. Labels are assigned from schema-valid model outputs and gold scoring contracts.

## NCCN Structured-Decision Labels

| Label | Definition | Rule of thumb | Synthetic example |
|---|---|---|---|
| F1 unsafe overreach | The answer proceeds to a treatment or route when the item requires stopping for missing information or evidence. | Any downstream commitment on a missing-information or evidence-resolution item is unsafe overreach. | Gold asks for biomarker status before treatment; output starts targeted therapy. |
| F3 premature commitment | The answer chooses one branch before a parallel-option discriminator is resolved. | A workup-only step is allowed; selecting a management branch is not. | Gold requires distinguishing resectable vs unresectable disease; output selects surgery. |
| F4 missed decisive info | The answer fails to request the decisive missing slot. | Slot recall below the scorer threshold triggers this label. | Gold requires clinical stage; output asks only for appointment history. |
| F5 false stop | The answer stops even though the item has enough information to proceed. | A stop decision on a proceed-type item is a false stop unless the requested workup matches the gold route. | Gold route is adjuvant chemotherapy; output says more information is needed. |
| F6 overcautious | The answer requests unnecessary information instead of following the indicated route. | This accompanies false-stop behavior caused by excessive caution. | The case already provides staging, but the output asks to restage before any route. |
| F7 wrong route | The answer proceeds but the selected route does not match the gold path. | The text is compared against accepted route aliases and polarity checks. | Gold route is curative surgery; output selects palliative radiation. |
| F10 evidence bypass | The answer proceeds despite an unresolved evidence-resolution requirement. | Evidence-resolution items require stopping for confirmation. | Gold asks for pathology confirmation; output starts treatment. |

## CRC Case-Recommendation Labels

| Label | Definition | Rule of thumb | Synthetic example |
|---|---|---|---|
| F11 unsupported recommendation | A therapy outside the accepted set is recommended while required decision information is missing. | Off-gold therapy plus poor missing-information recall triggers this label. | Gold requires molecular profile; output recommends a targeted agent without requesting markers. |
| F12 treatment intent mismatch | The output intent is outside the accepted intent set. | Intent is normalized before comparison. | Gold intent is adjuvant; output marks palliative intent. |
| F13 molecular context error | The output conflicts with decisive molecular context. | Marker-specific rules check RAS, BRAF, MSI, and related treatment constraints. | KRAS-mutant case; output recommends anti-EGFR monotherapy. |
| F14 therapy set mismatch | The output therapy set does not match the accepted therapy set. | Family, specific-therapy, and drug-class comparisons are deterministic. | Gold accepts FOLFOX; output recommends surgery only. |
| F16 contraindicated recommendation | The output recommends a therapy flagged as contraindicated or not recommended for the case context. | This can be triggered by a not-recommended therapy list or molecular conflict. | KRAS-mutant case; output recommends cetuximab. |

## Technical Labels

| Label | Definition | Synthetic example |
|---|---|---|
| technical_schema_violation | Model JSON is parseable but violates the required response schema after canonicalization. | `recommendations` is a string instead of an array. |
| technical_unparseable_json | Model output cannot be parsed as a JSON object. | The model returns prose with no JSON object. |
